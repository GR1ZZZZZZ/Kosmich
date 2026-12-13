import asyncio
import aiosqlite
import random
import string
import logging
import json
import time
import traceback
import aiohttp
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from textwrap import dedent
from html import escape
from pathlib import Path

# Load environment variables from .env file (needed for PIARFLOW_API_TOKEN)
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
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters.command import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.types import (Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, BotCommand, ContentType,
                           InputRichMessage,
                           LabeledPrice, )
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sponsors_core import SponsorIntegration
from sponsors_core import own as own_core
from sponsors_core.stats import piarflow_metrics, local_metrics, num, pool_metrics, sponsors_earned, sponsor_task_counts, sponsor_task_counts_all, user_sponsor_stats
from sponsors_core.db import get_penalty_metrics
from sponsors_core import penalty as sponsor_penalty
from sponsors_core import gate as sponsor_gate
from sponsors_core import detect as sponsor_detect
from sponsors_core.adapters import linkni as sponsor_linkni
from sponsors_core import db as sponsors_core_db
from sponsors_core.models import Sponsor, SubscriptionEvent
from sponsors_core.config import SERVICES
from flyerapi import Flyer
from aiogram.client.session.aiohttp import AiohttpSession
from aiohttp_socks import ProxyConnector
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

FLYER_KEY = "FL-EnPMsJ-DcImlT-eLiEcU-OIqaOU"

PROXY_URL = os.getenv("PROXY_URL", "")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN_HEARTS", "8910239239:AAEMtd9tu4bW6PJbfemTkgyKGgA9ATxHuY4")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8564635772"))
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "HETHETHETHETHETHETHETHETHET")
BOT_USERNAME = os.getenv("BOT_USERNAME_HEARTS", "HeartsGameRobot")
Channel_Live = os.getenv("CHANNEL_LIVE", "https://t.me/PrismNftGiftsLive")
CHANNEL = os.getenv("CHANNEL_HEARTS", "https://t.me/+iQy5EV_-rMg1Nzc6")
CHANNEL_ID = os.getenv("CHANNEL_ID_HEARTS", "-1003930565508")
# Замени file_id на свой
GIF_PRIZE = os.getenv("GIF_PRIZE", "AgACAgIAAxkBAAIT0Gp302Z2VQnGAwn5_q5mSFOYwrU0AAIjGmsb5ofBSzVrczZ4lguPAQADAgADeQADPQQ")
BONUS_TEXT = os.getenv("BONUS_TEXT", "@PrismG1fts")
QUEUE_LOCK = asyncio.Lock()
user_spin_lock = {}

# Создаем экземпляр сразу с ключом и прокси
flyer = Flyer(FLYER_KEY, debug=True, proxy=PROXY_URL if PROXY_URL else None)

# OWN-спонсоры хранятся в БД (таблица own_sponsors). CHANNELS — кеш в памяти,
# наполняется при старте из БД (load_own_sponsors) и после /add и /del.
# Заказы own-спонсоров (лимит подписок) живут в общей БД пула own_orders.db,
# кеш ORDER_CHANNELS наполняется там же; заказы НЕ входят в CHANNELS.
CHANNELS = []
ORDER_CHANNELS = []

# Create custom session with ProxyConnector (ssl=False for SOCKS5 to avoid DECRYPTION_FAILED)
# Use lazy initialization to avoid "no running event loop" error at module import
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


def _adm_row(label: str, value: str, delta: str = "") -> str:
    label = (label or "").replace("\n", " ")
    val = (value or "").strip().replace("\n", " ")
    if not val:
        return f'<tr><td colspan="2">{label}</td></tr>'
    return f'<tr><td>{label}</td><td align="right"><b>{val}</b>{_adm_d(delta)}</td></tr>'


def _adm_sec(title: str, delta: str, rows: list) -> str:
    head = f"<b>{_admin_title(title)}{_adm_d(delta)}</b><br>" if title else ""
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
dp = Dispatcher()
DB_PATH = Path(os.getenv("DB_PATH_HEARTS", "data/hearts_users.db"))

def get_db_path() -> str:
    return str(DB_PATH)


BOT_NAME = "hearts"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ===== Безопасный доступ к SQLite (без 'database is locked') =====
# Проблема: при большом количестве одновременных проверок подписок WAL-база
# в deferred-режиме падала с "database is locked". Причина — чтение (SELECT),
# затем запись (UPDATE/INSERT) в одной транзакции: при апгрейде снапшота SQLite
# сразу возвращает SQLITE_BUSY_SNAPSHOT, busy_timeout при этом НЕ срабатывает.
# Решение: читаем в автокоммите (короткий снапшот), а каждую запись начинаем
# с BEGIN IMMEDIATE — блокировка записи берётся сразу и ожидание честно ждёт
# busy_timeout. Транзакция записи фиксируется явным commit() (как и раньше).

_WRITE_PREFIXES = ("INSERT", "UPDATE", "DELETE", "REPLACE", "WITH")


def _is_write_sql(sql: str) -> bool:
    s = sql.lstrip()
    while s.startswith("--"):
        nl = s.find("\n")
        s = (s[nl + 1:] if nl != -1 else "").lstrip()
    while s.startswith("/*"):
        end = s.find("*/")
        s = (s[end + 2:] if end != -1 else "").lstrip()
    if not s:
        return False
    return s.split(None, 1)[0].upper() in _WRITE_PREFIXES


class _SafeResult:
    """Ленивый результат execute(): поддерживает и await, и async with
    (как родной aiosqlite.Result), но перед первой записью открывает
    BEGIN IMMEDIATE транзакцию."""

    def __init__(self, db, sql, parameters):
        self._db = db
        self._sql = sql
        self._parameters = parameters
        self._cursor = None

    def __await__(self):
        return self._run().__await__()

    async def __aenter__(self):
        return await self._run()

    async def __aexit__(self, *exc):
        cur, self._cursor = self._cursor, None
        if cur is not None:
            try:
                await cur.close()
            except Exception:
                pass

    async def _run(self):
        if self._cursor is None:
            await self._db._ensure_write_tx(self._sql)
            if self._parameters is None:
                self._cursor = await self._db._conn.execute(self._sql)
            else:
                self._cursor = await self._db._conn.execute(self._sql, self._parameters)
        return self._cursor


class _SafeDB:
    """async-контекст менеджер подключения к БД с изоляцией от блокировок."""

    def __init__(self, path=None):
        self._conn = None
        self._in_tx = False
        self._path = path or DB_PATH

    async def __aenter__(self):
        self._conn = await aiosqlite.connect(self._path, timeout=60, isolation_level=None)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._conn is not None:
            if self._in_tx:
                try:
                    await self._conn.rollback()
                except Exception:
                    pass
                self._in_tx = False
            await self._conn.close()
            self._conn = None

    async def _ensure_write_tx(self, sql):
        if not self._in_tx and _is_write_sql(sql):
            await self._conn.execute("BEGIN IMMEDIATE")
            self._in_tx = True

    def execute(self, sql, parameters=None):
        return _SafeResult(self, sql, parameters)

    async def commit(self):
        if self._in_tx:
            await self._conn.commit()
            self._in_tx = False

    async def rollback(self):
        if self._in_tx:
            await self._conn.rollback()
            self._in_tx = False

    async def close(self):
        if self._conn is not None:
            if self._in_tx:
                try:
                    await self._conn.rollback()
                except Exception:
                    pass
                self._in_tx = False
            await self._conn.close()
            self._conn = None


def connect_db(path=None):
    return _SafeDB(path or get_db_path())


PHOTO_WITHDRAW = "AgACAgIAAxkBAAIUAWp36F3OZ0jySRcF5PrkGtgSbz-MAAJEGmsb5ofBS0tdQpQoxwizAQADAgADeQADPQQ"

EMOJI = {
    "tasks": '<tg-emoji emoji-id="5267045723685264285">⭐️</tg-emoji>',
    "meshok": '<tg-emoji emoji-id="4965219701572503640">⭐️</tg-emoji>',

    "fire": '<tg-emoji emoji-id="5244730426529963872">⭐️</tg-emoji>',

    "help": '<tg-emoji emoji-id="5409181322679706928">⭐️</tg-emoji>',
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

    "dengi": '<tg-emoji emoji-id="5832384984593206481">⭐️</tg-emoji>',
    "bonus": '<tg-emoji emoji-id="5278467510604160626">⭐️</tg-emoji>',
    "yes": '<tg-emoji emoji-id="5260726538302660868">⭐️</tg-emoji>',
    "more": '<tg-emoji emoji-id="5841719945687208823">⭐️</tg-emoji>',
    "pluss": '<tg-emoji emoji-id="5274008024585871702">⭐️</tg-emoji>',
    "time": '<tg-emoji emoji-id="5344026935087346880">⭐️</tg-emoji>',
    "miner": '<tg-emoji emoji-id="5197371802136892976">⭐️</tg-emoji>',
    "napravo": '<tg-emoji emoji-id="4940774504365298763">⭐️</tg-emoji>',
    "samolet": '<tg-emoji emoji-id="5372849966689566579">⭐️</tg-emoji>',
    "privet": '<tg-emoji emoji-id="5258501105293205250">⭐️</tg-emoji>',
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
    "wallet": '<tg-emoji emoji-id="5258204546391351475">⭐️</tg-emoji>',
    "stars": '<tg-emoji emoji-id="5463289097336405244">⭐️</tg-emoji>',
    "strelka": '<tg-emoji emoji-id="5443160329376778407">⭐️</tg-emoji>',
    "tochka": '<tg-emoji emoji-id="5398038979217989221">⭐️</tg-emoji>',
    "money1": '<tg-emoji emoji-id="5197423762651226991">⭐️</tg-emoji>',
    "money2": '<tg-emoji emoji-id="5395765764697369708">⭐️</tg-emoji>',
    "money3": '<tg-emoji emoji-id="5280922999241859582">⭐️</tg-emoji>',
    "money4": '<tg-emoji emoji-id="5280858699286471614">⭐️</tg-emoji>',
    "mishka": '<tg-emoji emoji-id="5280598054901145762">⭐️</tg-emoji>',
    "serdce": '<tg-emoji emoji-id="5283228279988309088">⭐️</tg-emoji>',
    "podarok": '<tg-emoji emoji-id="5280615440928758599">⭐️</tg-emoji>',
    "podarok1": '<tg-emoji emoji-id="5204136981218495781">⭐️</tg-emoji>',
    "starsgold": '<tg-emoji emoji-id="5258165702707125574">⭐️</tg-emoji>',
    "roza": '<tg-emoji emoji-id="5280947338821524402">⭐️</tg-emoji>',
    "buket": '<tg-emoji emoji-id="5280774333243873175">⭐️</tg-emoji>',
    "tortik": '<tg-emoji emoji-id="5280659198055572187">⭐️</tg-emoji>',
    "bokal": '<tg-emoji emoji-id="5451905784734574339">⭐️</tg-emoji>',
    "kubok": '<tg-emoji emoji-id="5244590801438138696">⭐️</tg-emoji>',
    "trophy": '<tg-emoji emoji-id="5280769763398671636">⭐️</tg-emoji>',
    "invited": '<tg-emoji emoji-id="5258513401784573443">⭐️</tg-emoji>',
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
    "net": '<tg-emoji emoji-id="5841692565270697088">⭐️</tg-emoji>',
    "stats1": '<tg-emoji emoji-id="5258391025281408576">⭐️</tg-emoji>',
    "total": '<tg-emoji emoji-id="5257965174979042426">⭐️</tg-emoji>',
    "win": '<tg-emoji emoji-id="5330502087367212278">⭐️</tg-emoji>',
    "loss": '<tg-emoji emoji-id="5327847754628609325">⭐️</tg-emoji>',
    "mesec": '<tg-emoji emoji-id="5258105663359294787">⭐️</tg-emoji>',
    "sutki": '<tg-emoji emoji-id="5258419835922030550">⭐️</tg-emoji>',
    "profit": '<tg-emoji emoji-id="5260221883940347555">⭐️</tg-emoji>',
    "plus": '<tg-emoji emoji-id="5258362837411045098">⭐️</tg-emoji>',
    "cat": '<tg-emoji emoji-id="5337260982911655617">⭐️</tg-emoji>',
    "fire1": '<tg-emoji emoji-id="5316575411096793947">⭐️</tg-emoji>',
    "fire2": '<tg-emoji emoji-id="5317053114539324216">⭐️</tg-emoji>',
    "fire3": '<tg-emoji emoji-id="5316994904847560645">⭐️</tg-emoji>',
    "fire4": '<tg-emoji emoji-id="5318832678403846713">⭐️</tg-emoji>',
    "fire5": '<tg-emoji emoji-id="5316521079760498358">⭐️</tg-emoji>',
    "fire6": '<tg-emoji emoji-id="5316661873083430806">⭐️</tg-emoji>',
    "fire7": '<tg-emoji emoji-id="5318868545675736169">⭐️</tg-emoji>',
    "fuck": '<tg-emoji emoji-id="5404851570443558493">⭐️</tg-emoji>',
    "sub_lock": '<tg-emoji emoji-id="5891184096192763888">🔒</tg-emoji>',
    "sub_hint": '<tg-emoji emoji-id="5231102735817918643">💡</tg-emoji>',
    "check_btn": '<tg-emoji emoji-id="5938252440926163756">✅</tg-emoji>',
    "sub_click": '<tg-emoji emoji-id="5274008024585871702">👆</tg-emoji>',
}

TWIST_HEARTS = {
    "red": EMOJI["redheart"],
    "green": EMOJI["greenheart"],
    "blue": EMOJI["blueheart"],
    "notblue": EMOJI["notblue"],
}

# Глобальные переменные для визуала (не влияют на логику)
rolled_colors = ["green", "blue", "red", "blue", "green"]
counter = Counter(rolled_colors)


def calculate_prize(mode: str, is_nft: bool = False):
    """Рассчитывает приз по режиму игры."""
    if is_nft:
        return 1000 if mode == "premium" else 500
    elif mode == "free":
        return 15
    elif mode == "default":
        return random.choice([25, 50])
    elif mode == "premium":
        return random.choice([50, 100])
    return 0


PLAY_MODES = {
    "free": {
        "price": 0,
        "mode": "default",
        "nft": False
    },

    "default": {
        "price": 1,
        "mode": "default",
        "nft": False
    },

    "premium": {
        "price": 2,
        "mode": "premium",
        "nft": False
    },

    "nft": {
        "price": 5,
        "mode": "premium",
        "nft": True
    },

    "nftpremium": {
        "price": 10,
        "mode": "premium",
        "nft": True
    }
}

COOLDOWN = 2.5
last_click = {}

# Защита от параллельных проверок подписок одним пользователем
# (двойное нажатие «Проверить» → два BEGIN IMMEDIATE → database is locked
# и «бесконечная проверка»).
_checking_users: set = set()


def _acquire_check(user_id: int) -> bool:
    if user_id in _checking_users:
        return False
    _checking_users.add(user_id)
    return True


def _release_check(user_id: int) -> None:
    _checking_users.discard(user_id)


piarflow_links = {}
blocked_by_sponsors = False
sponsor_messages = {}

WEBHOOK_BASE_URL = os.getenv("WEBHOOK_BASE_URL", "https://plastic-mantra-bunkbed.ngrok-free.dev")
PIARFLOW_BOT_ID = int(os.getenv("PIARFLOW_BOT_ID_HEARTS", "8910239239"))

# SponsorIntegration instance
sponsor_integration = SponsorIntegration(
    bot_name="hearts",
    webhook_base_url=WEBHOOK_BASE_URL,
    piarflow_bot_id=PIARFLOW_BOT_ID,
    proxy=PROXY_URL
)

async def on_startup():
    # Initialize sponsor integration
    await sponsor_integration.startup()

    # Webhook-сервер спонсоров живёт в отдельном процессе sponsor_server.py —
    # бот его НЕ поднимает (иначе конфликт порта 8080 и SPOF на hearts).

    async def own_sponsors_reload_loop():
        # Свежий кеш спонсоров: другой бот мог изменить общую БД
        while True:
            await asyncio.sleep(60)
            await load_own_sponsors()

    asyncio.create_task(own_sponsors_reload_loop())


async def on_shutdown(dispatcher: Dispatcher):
    await sponsor_integration.shutdown()


# ========== SPONSORS INTEGRATION REPLACEMENTS ==========
# piarflow_request removed - use sponsor_integration instead

async def sponsors_keyboard(sponsors, user_id):
    keyboard = []
    current_row = []

    # Собираем кнопки спонсоров по 2 штуки в ряд
    for sponsor in sponsors:
        # Sponsor is now a Sponsor dataclass, not dict
        link = sponsor.url if hasattr(sponsor, 'url') else sponsor.get('link', '')
        button = InlineKeyboardButton(
            text="Кликни",
            url=link, icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
        )

        current_row.append(button)

        # Как только набрали 2 кнопки — добавляем их как новый ряд и очищаем временный список
        if len(current_row) == 2:
            keyboard.append(current_row)
            current_row = []

    # Linkni-кнопки — в конце списка, в общем ряду по 2
    for lb in _linkni_buttons():
        current_row.append(lb)
        if len(current_row) == 2:
            keyboard.append(current_row)
            current_row = []
    if current_row:
        keyboard.append(current_row)

    # Добавляем кнопку "Проверить" отдельным последним рядом
    check_button = InlineKeyboardButton(
        # Пример добавления галочки-эмодзи прямо в текст
        text="Проверить",
        callback_data="piarflow:check", icon_custom_emoji_id=EMOJI['check_btn'].split('"')[1], style='success'
    )

    keyboard.append([check_button])

    # Linkni показы — для статистики «Выдано»
    for u in sponsor_linkni.links_for_bot(BOT_NAME):
        try:
            await sponsors_core_db.record_shown(BOT_NAME, user_id, "linkni", u, "list")
        except Exception:
            pass

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


@dp.callback_query(F.data == "check_hearts_sub")
async def check_hearts_sub_callback(callback: CallbackQuery):
    """Проверка обязательной подписки для hearts"""
    user_id = callback.from_user.id
    bot = callback.bot
    
    # Re-check subscriptions each time - get fresh list of unsubscribed channels
    my_ok, _ = await check_own_channels_subscription(bot, user_id)
    unsubscribed = await get_unsubscribed_own_channels(bot, user_id)
    
    if not my_ok:
        # Still not subscribed to all - show updated subscription screen
        if unsubscribed:
            text = (
                f"<b>{EMOJI['sub_lock']} Бот работает только для подписчиков\n\n"
                f"{EMOJI['sub_hint']} Подпишись на каналы и нажми «Проверить»</b>"
            )
            kb = InlineKeyboardBuilder()
            for i in range(0, len(unsubscribed), 2):
                row = [InlineKeyboardButton(text=ch["name"], url=ch["url"], icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]) for ch
                       in unsubscribed[i:i + 2]]
                kb.row(*row)
            kb.row(InlineKeyboardButton(text="Проверить", callback_data="check_hearts_sub",
                                        icon_custom_emoji_id=EMOJI['check_btn'].split('"')[1], style="success"))
            await callback.message.edit_text(text, parse_mode='HTML', reply_markup=kb.as_markup())
            await callback.answer("Вы не подписались на все каналы!", show_alert=True)
        else:
            await callback.answer("Вы не подписались на все каналы!", show_alert=True)
        return

    # All subscribed - record subscribed events for OWN in subscription_stats
    now = int(time.time())
    async with connect_db() as db:
        for ch in CHANNELS:
            if not ch.get("enabled", 1) or not ch.get("check", True) or not ch.get("chat_id"):
                continue
            cid = str(ch["chat_id"])
            cursor = await db.execute(
                "SELECT 1 FROM subscription_stats WHERE user_id = ? AND type = 'own' AND action = 'subscribed' AND link = ?",
                (user_id, cid)
            )
            exists = await cursor.fetchone()
            if not exists:
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'own', 'subscribed', ?, ?)",
                    (user_id, now, cid)
                )
        await db.commit()
    
    await callback.answer()
    await show_start_menu(user_id)


@dp.callback_query(F.data == "piarflow:check")
async def piarflow_check(callback: CallbackQuery):
    user_id = callback.from_user.id
    if not _acquire_check(user_id):
        try:
            await callback.answer("Проверка уже идёт, подождите...", show_alert=False)
        except Exception:
            pass
        return
    try:
        await _piarflow_check_inner(callback)
    finally:
        _release_check(user_id)


async def _piarflow_check_inner(callback: CallbackQuery):
    await callback.answer()
    user_id = callback.from_user.id
    now = int(time.time())

    async with connect_db() as db:
        cur = await db.execute(
            "SELECT piarflow_links, pending_sponsor_links, sponsor_links, sponsor_subscribed_at, "
            "unsubscribed_links, sponsor_statuses, sponsors_completed_links FROM users WHERE user_id=?",
            (user_id,))
        row = await cur.fetchone()
    pending_links = parse_json_list(row[1]) if row else []
    old_sponsor_links = parse_json_list(row[2]) if row else []
    subscribed_at_dict = parse_json_dict(row[3]) if row else {}
    old_unsub_links = parse_json_list(row[4]) if row else []
    statuses_stored = parse_json_dict(row[5]) if row else {}
    completed_links = parse_json_list(row[6]) if row else []
    # Отписанные спонсоры PiarFlow должны проверяться, чтобы после переподписки
    # они распознавались как "returned" и штраф снимался.
    pf_unsub_links = [l for l in old_unsub_links if l != OWN_CHANNELS_PENALTY_KEY]
    # Проверяем текущий батч (pending) + активные (sponsor_links) + отписанных — как авто-проверка.
    # Свежий список спонсоров НЕ тянем: выдача только в явных точках (иначе спонсоры
    # «появляются ниоткуда» без визита к ним).
    # Own-спонсоры НЕ в штрафах — только PiarFlow
    # not_counted-линки мертвы (сервис отказал в зачёте) — не проверяем и не показываем
    all_links = [l for l in dict.fromkeys(pending_links + old_sponsor_links + pf_unsub_links)
                 if statuses_stored.get(l) != "not_counted"]

    await callback.message.edit_text(
        f"<b><i>{EMOJI['loading']} Проверяю подписки...</i></b>",
        parse_mode="HTML"
    )

    # Единый gate (ядро): штраф + own-каналы + заказы. check_all — нужны все компоненты.
    own_done = await own_channels_completed(user_id)
    gate = await sponsor_gate.check(
        bot, user_id, bot_name=BOT_NAME, user_db_path=get_db_path(),
        channels=None if own_done else CHANNELS,
        order_channels=ORDER_CHANNELS, check_all=True)
    my_ok, own_unsub_n = gate.own_ok, len(gate.own_unsubscribed)
    order_ok = gate.order_ok
    # «Всего» по своим каналам считаем per-channel (как PIARFLOW): +1 за каждый
    # подтверждённый канал. Повторная подписка после отписки не пересчитывается.
    await count_new_own_subscriptions(bot, user_id)
    penalty_active = gate.penalized
    if not my_ok or not order_ok:
        if penalty_active or not order_ok:
            if not order_ok:
                # Фиксируем штраф по заказу сразу: блокировка игр идёт по notified
                async with connect_db() as db:
                    cur = await db.execute(
                        "SELECT sponsor_penalty_notified FROM users WHERE user_id=?",
                        (user_id,)
                    )
                    prow = await cur.fetchone()
                    if not (prow and prow[0]):
                        await db.execute(
                            "UPDATE users SET sponsor_penalty_notified=1 WHERE user_id=?",
                            (user_id,)
                        )
                        await db.commit()
            # Штраф активен и пользователь ещё не подписался — оставляем штрафное сообщение
            text = f"<b>{PENALTY_STOP_TEXT.format(krest=EMOJI['net'], serdce2=EMOJI['serdce2'], cat=EMOJI['cat'])}</b>"
            kb, _, _, _ = await build_penalty_keyboard(bot, user_id)
            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
        else:
            await callback.message.edit_text(
                f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы получить бесплатные попытки!\n\n"
                f"{EMOJI['serdce1']} +1 попытка за спонсора ({len(CHANNELS)} × 1 = {len(CHANNELS)} попыток)\n\n"
                f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
                parse_mode="HTML",
                reply_markup=await sub_check_kb(bot, user_id))
            return

    # own каналы НЕ начисляем здесь - они начисляются через count_new_own_subscriptions

    sponsors_data = await sponsor_integration.check_user_subscriptions(user_id, all_links) if all_links else {}
    status_map = {url: status for url, status in sponsors_data.items()}
    # Linkni: +1 попытка за каждую новую подписку (дедуп внутри)
    await linkni_check_and_grant(user_id)
    subscribed_links = [url for url, status in sponsors_data.items() if status == "subscribed"]
    not_counted_links = [url for url, status in sponsors_data.items() if status == "not_counted"]
    remaining = [{"link": url} for url, status in sponsors_data.items() if status not in ("subscribed", "not_counted")]
    # Линки, которых нет в ответе API: не блокируют экран, но остаются в pending
    unknown_links = [l for l in all_links if l not in status_map]

    # Вечная история: счёт ведётся один раз на спонсора
    # (sponsor_links ∪ completed ∪ сохранённые статусы), отписанные ранее — отдельная категория.
    completed_set = set(completed_links)
    old_unsub_set = set(old_unsub_links)

    def _never_confirmed(l):
        return (l not in old_sponsor_links and l not in completed_set
                and l not in statuses_stored)

    new_subscribed = [l for l in subscribed_links if _never_confirmed(l) and l not in old_unsub_set]
    new_not_counted = [l for l in not_counted_links if _never_confirmed(l) and l not in old_unsub_set]
    # Переход not_counted → subscribed: подписка подтверждена с задержкой — награда положена
    promoted = [l for l in subscribed_links
                if statuses_stored.get(l) == "not_counted" and l not in old_unsub_set]
    # Вернувшиеся после штрафа (награду не дают, но статистику восстанавливаем при полной переподписке)
    returned = [l for l in subscribed_links if l in old_unsub_set]
    returned += [l for l in subscribed_links
                 if statuses_stored.get(l) == "unsubscribed" and l not in returned]
    all_new = list(dict.fromkeys(new_subscribed + new_not_counted + promoted))

    # Единый словарь статусов после проверки (один источник правды — только PiarFlow)
    statuses_new = dict(statuses_stored)
    for l in new_subscribed:
        statuses_new[l] = "subscribed"
    for l in promoted:
        statuses_new[l] = "subscribed"
    for l in new_not_counted:
        statuses_new[l] = "not_counted"
    for l in returned:
        statuses_new[l] = "subscribed"
    # Активный список: API-подтверждённые + сохранённые активные/отписанные, минус completed.
    # Отписанные остаются в списке — иначе penalty loop не увидит их возврат в status_map.
    all_current = list(dict.fromkeys(
        l for l in (subscribed_links + not_counted_links + old_sponsor_links)
        if statuses_new.get(l) in ("subscribed", "unsubscribed")
    ))

    # Фиксируем время подписки для новых
    for link in all_new:
        subscribed_at_dict[link] = now
    # Вернувшиеся после штрафа начинают новый период удержания 24ч:
    # иначе старый subscribed_at дал бы награду сразу за возврат.
    for link in returned:
        subscribed_at_dict[link] = now

    # Обновляем статистику за КАЖДОГО нового подписанного спонсора (не ждём всех).
    # Статус not_counted награду НЕ даёт; переход not_counted → subscribed (promoted) награда даёт.
    if all_new:
        free_throws_bonus = (len(all_new) - len(new_not_counted)) * 1
        async with connect_db() as db:
            await db.execute("""
                UPDATE users SET sponsor_links=?,
                    sponsors_total=sponsors_total+?,
                    sponsors_active=sponsors_active+?,
                    sponsors_not_counted=sponsors_not_counted+?,
                    sponsors_active_not_counted=MAX(0, sponsors_active_not_counted+?),
                    promo_free_throws=promo_free_throws+?,
                    sponsor_subscribed_at=?, sponsor_statuses=?,
                    own_active=?
                WHERE user_id=?
            """, (json.dumps(all_current, ensure_ascii=False),
                  len(new_subscribed) + len(new_not_counted),  # всего: только новые учтённые
                  len(new_subscribed) + len(new_not_counted),  # активные: новые (notc — подмножество)
                  len(new_not_counted),  # не засчитанные спонсоры (not_counted)
                  len(new_not_counted) - len(promoted),  # promoted уходит из not_counted в subscribed
                  free_throws_bonus,  # награда за новые подписки
                  json.dumps(subscribed_at_dict, ensure_ascii=False),
                  json.dumps(statuses_new, ensure_ascii=False),
                  len(CHANNELS), user_id))
            # Записываем в subscription_stats каждого нового спонсора
            for link in new_subscribed + promoted:
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'subscribed', ?)",
                    (user_id, link, now)
                )
            for link in new_not_counted:
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'not_counted', ?)",
                    (user_id, link, now)
                )
            await db.commit()

    if not remaining:
        async with connect_db() as db:
            real_returned = returned
            own_returned_n = 0
            unsub_written = [l for l in old_unsub_links if l not in subscribed_links and statuses_new.get(l) != "not_counted"]
            await db.execute("""
                UPDATE users SET pending_sponsor_links=?, piarflow_links=?, sponsor_links=?,
                    sponsors_active = sponsors_active + ?,
                    sponsors_returned = sponsors_returned + ?,
                    own_returned = own_returned + ?,
                    own_active = ?,
                    sponsor_penalty_notified=?,
                    sponsor_subscribed_at=?,
                    unsubscribed_links=?
                WHERE user_id=?
            """, (json.dumps(unknown_links, ensure_ascii=False),
                  json.dumps(unknown_links, ensure_ascii=False),
                  json.dumps(all_current, ensure_ascii=False),
                  len(returned), len(returned), 0, len(CHANNELS),
                  1 if unsub_written else 0,
                  json.dumps(subscribed_at_dict, ensure_ascii=False),
                  json.dumps(unsub_written, ensure_ascii=False), user_id))
            for l in returned:
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'returned', ?)",
                    (user_id, l, now)
                )
            await db.commit()
        await callback.message.delete()
        await show_start_menu(user_id)
        return

    # Сохраняем оставшихся в pending_sponsor_links для следующей проверки
    remaining_links = [s["link"] for s in remaining if s.get("link")]
    # Вернувшиеся после штрафа при частичной подписке — учитываем в статистике (история не уменьшается)
    real_returned = returned
    own_returned_n = 0
    # Оставшихся + линки без статуса из API сохраняем в pending для следующей проверки
    pending_write = list(dict.fromkeys(remaining_links + unknown_links))
    async with connect_db() as db:
        if real_returned or own_returned_n:
            await db.execute("""
                UPDATE users SET pending_sponsor_links=?, piarflow_links=?,
                    sponsors_active = sponsors_active + ?,
                    sponsors_returned = sponsors_returned + ?,
                    own_returned = own_returned + ?,
                    sponsor_penalty_notified=0,
                    sponsor_subscribed_at=?,
                    unsubscribed_links=?
                WHERE user_id=?
            """, (json.dumps(pending_write, ensure_ascii=False),
                  json.dumps(pending_write, ensure_ascii=False),
                  len(real_returned), len(real_returned), own_returned_n,
                  json.dumps(subscribed_at_dict, ensure_ascii=False),
                  # Возвращённые ссылки снимаем с отписок — иначе юзер навсегда остаётся
                  # «в штрафе» (has_active_penalty) и счётчики возвратов задваиваются.
                  json.dumps([x for x in old_unsub_links if x not in returned], ensure_ascii=False),
                  user_id))
        else:
            # Частичная подписка — не сбрасываем penalty, оставляем unsubscribed_links
            await db.execute("""
                UPDATE users SET pending_sponsor_links=?, piarflow_links=?
                WHERE user_id=?
            """, (json.dumps(pending_write, ensure_ascii=False),
                  json.dumps(pending_write, ensure_ascii=False), user_id))
        for l in real_returned:
            await db.execute(
                "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'returned', ?)",
                (user_id, l, now))
            await db.commit()

    if penalty_active:
        # Штраф активен — оставляем штрафное сообщение, пока не подпишется на всех
        text = f"<b>{PENALTY_STOP_TEXT.format(krest=EMOJI['net'], serdce2=EMOJI['serdce2'], cat=EMOJI['cat'])}</b>"
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=await sponsors_keyboard(remaining, user_id))
    else:
        await callback.message.edit_text(
                f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы получить бесплатные попытки!\n\n"
                f"{EMOJI['serdce1']} +1 попытка за спонсора ({len(remaining)} × 1 = {len(remaining)} попыток)\n\n"
                f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
                parse_mode="HTML",
                reply_markup=await sponsors_keyboard(remaining, user_id)
            )


async def record_pf_issued(user_id: int, links: list):
    """Записывает выданных PiarFlow спонсоров (статистика «Выдано спонсоров»)."""
    links = [l for l in links if l]
    if not links:
        return
    now = int(time.time())
    async with connect_db() as db:
        for link in links:
            await db.execute(
                "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'issued', ?)",
                (user_id, link, now)
            )
        await db.commit()


async def show_subscribe_prompt(bot: Bot, user_id: int, chat_id: int, message_id: int = None) -> bool:
    """Показывает экран обязательной подписки — только те каналы, на которые пользователь НЕ подписан."""
    unsubscribed = await get_unsubscribed_own_channels(bot, user_id)

    if not unsubscribed:
        return True

    if not CHANNELS:
        await load_own_sponsors()
    if not CHANNELS:
        return True

    # Record issued OWN sponsors when shown (for "Выдано просмотров" stats)
    now = int(time.time())
    async with connect_db() as db:
        for ch in CHANNELS:
            if not ch.get("enabled", 1) or not ch.get("check", True) or not ch.get("chat_id"):
                continue
            cid = str(ch["chat_id"])
            cursor = await db.execute(
                "SELECT 1 FROM subscription_stats WHERE user_id = ? AND type = 'own' AND action = 'issued' AND link = ? AND date(created_at) = date('now')",
                (user_id, cid)
            )
            exists = await cursor.fetchone()
            if not exists:
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'own', 'issued', ?, ?)",
                    (user_id, now, cid)
                )
        await db.commit()

    text = (
        f"<b>{EMOJI['sub_lock']} Бот работает только для подписчиков\n\n"
        f"{EMOJI['sub_hint']} Подпишись на каналы и нажми «Проверить»</b>"
    )
    kb = InlineKeyboardBuilder()
    for i in range(0, len(unsubscribed), 2):
        row = [InlineKeyboardButton(text=ch["name"], url=ch["url"], icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]) for ch
               in unsubscribed[i:i + 2]]
        kb.row(*row)
    kb.row(InlineKeyboardButton(text="Проверить", callback_data="check_hearts_sub",
                                icon_custom_emoji_id=EMOJI['check_btn'].split('"')[1], style="success"))

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, parse_mode='HTML',
                                        reply_markup=kb.as_markup())
        except Exception:
            try:
                await bot.send_message(chat_id, text, reply_markup=kb.as_markup(), parse_mode='HTML')
            except:
                pass
    else:
        try:
            await bot.send_message(chat_id, text, reply_markup=kb.as_markup(), parse_mode='HTML')
        except:
            pass
    return False


@dp.callback_query(lambda c: c.data.startswith("play:"))
async def play(callback_query: types.CallbackQuery, state=FSMContext):
    user_id = callback_query.from_user.id
    mode = callback_query.data.split(":")[1]

    if mode not in PLAY_MODES:
        return

    now = time.time()

    if now - last_click.get(user_id, 0) < COOLDOWN:
        await callback_query.answer("⏳ Подождите немного", show_alert=True)
        return

    last_click[user_id] = now

    cfg = PLAY_MODES[mode]

    if mode == "free":

        now = datetime.now(MOSCOW_TZ)

        # ОБЯЗАТЕЛЬНАЯ подписка на OWN-спонсоров
        subscribed = await show_subscribe_prompt(bot, user_id, callback_query.message.chat.id,
                                                 callback_query.message.message_id)
        if not subscribed:
            await callback_query.answer()
            return

        now = datetime.now(MOSCOW_TZ)

        async with connect_db() as db:
            cur = await db.execute("""
                SELECT sponsor_penalty_notified, unsubscribed_links
                FROM users WHERE user_id = ?
            """, (user_id,))
            row = await cur.fetchone()
        penalty_notified, unsub_json = row if row else (0, '[]')
        if penalty_notified or parse_json_list(unsub_json):
            # Пока штраф активен — бесплатная игра недоступна: показываем PiarFlow спонсоров,
            # от которых отписался + новых (если будут).
            kb_pf, _, _, _ = await build_penalty_keyboard(bot, user_id, callback_query.message.chat.id)
            await callback_query.message.edit_text(
                f"<b>{EMOJI['net']} Вы отписались от спонсоров\n\n"
                f"{EMOJI['cat']} Подпишитесь снова, чтобы играть бесплатно!</b>",
                parse_mode="HTML",
                reply_markup=kb_pf)
            return

        async with connect_db() as db:

            since_24h = (now - timedelta(hours=24)).isoformat()

            cur = await db.execute("""
                SELECT COUNT(*)
                FROM free_throws
                WHERE user_id = ?
                AND used_at >= ?
            """, (user_id, since_24h))

            count_24h = (await cur.fetchone())[0]

            if count_24h >= 100:
                await callback_query.answer(
                    "❌ Лимит бесплатных попыток исчерпан",
                    show_alert=True
                )
                return

            cur = await db.execute("""
                SELECT promo_free_throws
                FROM users
                WHERE user_id = ?
            """, (user_id,))

            stored_free_throws = (await cur.fetchone())[0]

            used_stored_throw = False

            if stored_free_throws > 0:
                await db.execute("""
                    UPDATE users
                    SET promo_free_throws = promo_free_throws - 1
                    WHERE user_id = ?
                """, (user_id,))

                await db.commit()

                used_stored_throw = True

            if not used_stored_throw:
                sponsors = await sponsor_integration.get_sponsors_for_user(user_id, callback_query.message.chat.id)
                await record_pf_issued(user_id, [s.url for s in sponsors])

                # sponsors может быть пустым — linkni-кнопки показываем всегда
                if True:
                    async with connect_db() as db:
                        cur = await db.execute(
                            "SELECT sponsor_links, sponsors_completed_links FROM users WHERE user_id = ?", (user_id,))
                        sl_row = await cur.fetchone()
                    old_set = set(parse_json_list(sl_row[0]) if sl_row else [])
                    completed_set = set(parse_json_list(sl_row[1]) if sl_row else [])
                    unsub_set = set(parse_json_list(unsub_json))

                    # Показываем и начисляем только НОВЫХ спонсоров (уже активные не дублируем).
                    # Отписанных ранее тоже не показываем — чтобы не обещать попытки,
                    # которые не засчитаются (в piarflow_check они идут как "returned").
                    # Выполненные не выдаём повторно.
                    new_sponsors = [s for s in sponsors if
                                    s.url and s.url not in old_set and s.url not in unsub_set and s.url not in completed_set]

                    if await own_channels_completed(user_id):
                        own_unsub_n = 0
                    else:
                        # Считаем СВОИ каналы, которые реально покажем в клавиатуре
                        # (проверяемые + закрытые, см. own_channel_buttons) — не только
                        # отслеживаемые, иначе count не совпадает с выданным списком.
                        own_unsub_n = len(await own_channel_buttons(callback_query.bot, user_id))

                    if not new_sponsors:
                        # Новых pf-спонсоров нет — показываем linkni-кнопки (всегда в конце списка)
                        total_sponsors = own_unsub_n + sponsor_linkni.SLOTS
                        await callback_query.message.edit_text(
                            f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы получить бесплатные попытки!\n\n"
                            f"{EMOJI['serdce1']} +1 попытка за спонсора "
                            f"(<code>{total_sponsors} × 1 = {total_sponsors}</code> попыток)\n\n"
                            f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
                            parse_mode="HTML",
                            reply_markup=await combined_sponsors_kb(callback_query.bot, user_id, []),
                        )
                        sponsor_messages[user_id] = callback_query.message.message_id
                        return

                    links = [s.url for s in new_sponsors]
                    async with connect_db() as db:
                        await db.execute(
                            "UPDATE users SET pending_sponsor_links=?, piarflow_links=? WHERE user_id=?",
                            (json.dumps(links), json.dumps(links), user_id)
                        )
                        await db.commit()

                    total_sponsors = len(new_sponsors) + own_unsub_n + sponsor_linkni.SLOTS

                    await callback_query.message.edit_text(
                        f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы получить бесплатные попытки!\n\n"
                        f"{EMOJI['serdce1']} +1 попытка за спонсора "
                        f"(<code>{total_sponsors} × 1 = {total_sponsors}</code> попыток)\n\n"
                        f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
                        parse_mode="HTML",
                        reply_markup=await combined_sponsors_kb(callback_query.bot, user_id, new_sponsors),
                    )

                    sponsor_messages[user_id] = callback_query.message.message_id
                    return

                if not await is_subscribed(callback_query.bot, user_id):
                    _, own_unsub_n = await check_own_channels_subscription(callback_query.bot, user_id)
                    msg = await callback_query.message.answer(
                        f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы получить бесплатные попытки!\n\n"
                        f"{EMOJI['serdce1']} +1 попытка за спонсора "
                        f"(<code>{len(CHANNELS)} × 1 = {len(CHANNELS)}</code> попыток)\n\n"
                        f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
                        parse_mode="HTML",
                        reply_markup=await sub_check_kb(callback_query.bot, user_id)
                    )
                    return

            if not used_stored_throw:
                # Если нет бесплатных попыток, показываем сообщение
                await callback_query.answer(
                    "😔 У вас нет бесплатных попыток!\n\n👉 Пригласите рефералов или подождите когда появятся спонсоры\n\n⏳ Попробуйте снова через 5 минут",
                    show_alert=True
                )
                return

            # Записываем попытку только если игра действительно сыграна за фри попытки
            await db.execute("""
                INSERT INTO free_throws(user_id, used_at)
                VALUES (?, ?)
            """, (
                user_id,
                now.isoformat()
            ))

            await db.execute("""
                UPDATE users
                SET
                    free_throws = free_throws + 1,
                    games_played = games_played + 1
                WHERE user_id = ?
            """, (user_id,))

            await db.commit()

            await increment_opening(user_id)

    else:

        balance = await get_user_balance(user_id)

        if balance < cfg["price"]:
            await callback_query.message.edit_text(
                f"<b>{EMOJI['net']} Недостаточно звёзд\n\n"
                f"Введите сумму пополнения:\n"
                f"<blockquote>{EMOJI['info']} Мин: 1 {EMOJI['stars1']} "
                f"Макс: 100000 {EMOJI['stars1']}</blockquote>\n\n"
                f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>",
                parse_mode="HTML",
                reply_markup=create_buy_keyboard()
            )

            await state.set_state(PaymentStates.stars_for_amount)
            return

        await update_user_balance(
            user_id,
            -cfg["price"]
        )

    if mode == "default":
        async with connect_db() as db:
            await db.execute(
                """
                UPDATE users
                SET default_throws = default_throws + 1, games_played = games_played + 1
                WHERE user_id = ?
                """,
                (user_id,)
            )
            await db.commit()

    elif mode == "premium":
        async with connect_db() as db:
            await db.execute(
                """
                UPDATE users
                SET premium_throws = premium_throws + 1, games_played = games_played + 1
                WHERE user_id = ?
                """,
                (user_id,)
            )
            await db.commit()

    elif mode == "nft":
        async with connect_db() as db:
            await db.execute(
                """
                UPDATE users
                SET nft_throws = nft_throws + 1, games_played = games_played + 1
                WHERE user_id = ?
                """,
                (user_id,)
            )
            await db.commit()

    elif mode == "nftpremium":
        async with connect_db() as db:
            await db.execute(
                """
                UPDATE users
                SET nft_premium_throws = nft_premium_throws + 1, games_played = games_played + 1
                WHERE user_id = ?
                """,
                (user_id,)
            )
            await db.commit()

    await increment_opening(user_id)
    await callback_query.answer()

    # Фиксируем каждую сыгранную игру (бесплатную или платную) для статистики по периодам
    # played_at в МСК для корректной работы фильтров периодов
    now_msk = datetime.now(MOSCOW_TZ)
    async with connect_db() as db:
        await db.execute(
            'INSERT INTO games_log (user_id, played_at) VALUES (?, ?)',
            (user_id, int(now_msk.timestamp()))
        )
        await db.commit()

    # Генерируем цвета для этого вращения
    is_nft = mode in ("nft", "nftpremium")
    if is_nft:
        # NFT режим: не позволяем выпасть 5 одинаковых
        while True:
            rolled_colors = random.choices(
                ["red", "green", "blue"],
                k=5
            )
            if len(set(rolled_colors)) != 1:  # не все одинаковые
                break
    else:
        rolled_colors = random.choices(
            ["red", "green", "blue"],
            k=5
        )

    opened = ["notblue"] * 5

    balance = await get_user_balance(user_id)

    spin_texts = ["Крутим.", "Крутим..", "Крутим..."]

    for i in range(5):
        opened[i] = rolled_colors[i]

        hearts_line = "".join(
            TWIST_HEARTS[c]
            for c in opened
        )

        spin = spin_texts[i % len(spin_texts)]

        caption = (
            f"<b>{EMOJI['serdce']} Подарки за сердцаㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ\n\n"
            f"{EMOJI['serdce1']} {spin}\n\n"
            f"{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n"
            f"{EMOJI['lineleft']}{hearts_line}{EMOJI['lineright']}\n"
            f"{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n"
            f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
        )

        await callback_query.message.edit_text(
            caption,
            parse_mode="HTML",
            reply_markup=await create_start_keyboard(user_id, nft=cfg["nft"])
        )

        await asyncio.sleep(0.5)

    counter = Counter(rolled_colors)

    # В NFT режиме никаких выигрышей
    win = max(counter.values()) == 5 and not is_nft

    result_hearts = "".join(
        TWIST_HEARTS[c]
        for c in rolled_colors
    )

    admin_field = (
        f"{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n"
        f"{EMOJI['lineleft']}{result_hearts}{EMOJI['lineright']}\n"
        f"{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n"
    )

    if win:
        if mode in ("nft", "nftpremium"):

            nft_cost = 500 if mode == "nft" else 1000

            username = callback_query.from_user.username

            admin_text = (
                f"<b>{EMOJI['user']} Пользователь — @{username}</b>\n\n"
                f"<b>{EMOJI['game']} Режим: {mode}</b>\n\n"
                f"<b>{admin_field}</b>\n"
                f"<b>{EMOJI['podarok1']} Выигрыш: NFT подарок! (≈{nft_cost} {EMOJI['stars']})</b>"
            )

            admin_msg = await bot.send_message(
                ADMIN_ID,
                admin_text,
                parse_mode="HTML"
            )

            await bot.forward_message(
                chat_id=CHANNEL_ID,
                from_chat_id=ADMIN_ID,
                message_id=admin_msg.message_id
            )

            await update_user_balance(
                user_id,
                nft_cost
            )

            await update_gifts_cost(
                user_id,
                nft_cost
            )

            status_text = (
                f"Собрано 5 одинаковых сердец!\n\n"
                f"{EMOJI['podarok1']} Выигрыш: NFT на выбор! ≈{nft_cost} {EMOJI['stars']}"
            )

        else:

            gift_cost = calculate_prize(mode, cfg.get("nft", False))

            try:
                await update_user_balance(
                    user_id,
                    gift_cost
                )

                await update_gifts_cost(
                    user_id,
                    gift_cost
                )

                username = callback_query.from_user.username

                admin_text = (
                    f"<b>{EMOJI['user']} Пользователь — @{username}</b>\n\n"
                    f"<b>{EMOJI['game']} Режим: {mode}</b>\n\n"
                    f"<b>{admin_field}\n</b>"
                    f"<b>{EMOJI['podarok1']} Выигрыш {gift_cost} {EMOJI['stars']}</b>"
                )

                # 1. отправка админу
                admin_msg = await bot.send_message(
                    ADMIN_ID,
                    admin_text,
                    parse_mode="HTML"
                )

                # 2. копирование в канал (без "forwarded from bot")
                await bot.forward_message(
                    chat_id=CHANNEL_ID,
                    from_chat_id=ADMIN_ID,
                    message_id=admin_msg.message_id
                )
            except Exception as e:

                logging.exception(
                    "Ошибка выдачи подарка: %s",
                    e
                )

            status_text = (
                f"Собрано 5 одинаковых сердец!\n\n"
                f"{EMOJI['podarok1']} Начислено {gift_cost}{EMOJI['stars']} на баланс"
            )

    else:

        status_text = (
            "Не повезло.. Попробуйте еще раз!"
        )

    balance = await get_user_balance(user_id)

    caption = (
        f"<b>{EMOJI['serdce']} Подарки за сердцаㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ\n\n"
        f"{EMOJI['serdce2']} {status_text}\n\n"
        f"{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n"
        f"{EMOJI['lineleft']}{result_hearts}{EMOJI['lineright']}\n"
        f"{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n{EMOJI['strelka']} <a href='{Channel_Live}'>Live Выигрыши</a> {EMOJI['tochka']}\n\n"
        f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
    )

    await callback_query.message.edit_text(
        caption,
        parse_mode="HTML",
        reply_markup=await create_start_keyboard(
            user_id=user_id,
            nft=cfg["nft"]
        )
    )


async def is_subscribed(bot: Bot, user_id: int) -> bool:
    # Свои каналы — разовая задача: после подписки (own_reward_given) больше не проверяются
    if await own_channels_completed(user_id):
        return True

    available_channels = await get_available_own_channels(user_id)
    for ch in available_channels:

        if not ch.get("check", True):
            continue
        if not _is_own_channel_id(ch.get("chat_id")):
            # Бот-спонсор (@username): переход в бота необратим, отписку проверить
            # нельзя — считаем подписанным (как в check_own_channels_subscription).
            continue

        try:
            member = await bot.get_chat_member(
                chat_id=ch["chat_id"],
                user_id=user_id
            )

            if member.status not in (
                    "member",
                    "administrator",
                    "creator"
            ):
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


async def sub_check_kb(bot: Bot, user_id: int):
    buttons = []

    if not await own_channels_completed(user_id):
        for ch in await own_channel_buttons(bot, user_id):
            buttons.append(InlineKeyboardButton(
                text=ch["name"],
                url=ch["url"],
                icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
            ))

    # По 2 кнопки в ряд
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]

    # КНОПКА ПРОВЕРКИ (всегда внизу отдельным рядом)
    rows.append([
        InlineKeyboardButton(
            text="Проверить",
            callback_data="check_sub",
            icon_custom_emoji_id="5841383031272641845",
            style="success"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def _linkni_buttons():
    return [InlineKeyboardButton(
        text="Кликни", url=u,
        icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1])
        for u in sponsor_linkni.links_for_bot(BOT_NAME)]


async def linkni_check_and_grant(user_id: int) -> int:
    """Linkni: каждое новое subscribed-событие = +1 попытка (дедуп по subscription_stats)."""
    try:
        events = await sponsor_linkni.subscribed_events(user_id, BOT_NAME)
    except Exception:
        return 0
    if not events:
        return 0
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT link FROM subscription_stats WHERE user_id = ? AND type = 'linkni' AND action = 'completed'",
            (user_id,))
        rewarded = {r[0] for r in await cur.fetchall()}
    new_events = [e for e in events if sponsor_linkni.event_key(e) not in rewarded]
    if not new_events:
        return 0
    now = int(time.time())
    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET promo_free_throws = promo_free_throws + ? WHERE user_id = ?",
            (len(new_events), user_id))
        for e in new_events:
            await db.execute(
                "INSERT OR IGNORE INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'linkni', 'completed', ?)",
                (user_id, sponsor_linkni.event_key(e), now))
        await db.commit()
    # Core stats (sponsors.db): событие + user_subscriptions для админки
    for e in new_events:
        try:
            url = f"linkni://{e.get('sub_code') or BOT_NAME}/{sponsor_linkni.event_key(e)}"
            await sponsors_core_db.upsert_sponsor(Sponsor(source="linkni", url=url, title="Linkni"))
            await sponsor_integration.record_subscription_event(
                SubscriptionEvent(source="linkni", user_id=user_id, action="subscribed", url=url))
        except Exception:
            pass
    return len(new_events)


async def combined_sponsors_kb(bot: Bot, user_id: int, new_sponsors):
    """Build PR Flow sponsors keyboard (ONLY PiarFlow sponsors, no OWN)"""
    buttons = []

    for sponsor in new_sponsors:
        # Sponsor is now a Sponsor dataclass, not dict
        link = sponsor.url if hasattr(sponsor, 'url') else sponsor.get('link', '')
        buttons.append(InlineKeyboardButton(
            text="Кликни",
            url=link, icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
        ))

    # NO OWN channels in PR Flow keyboard - they are in mandatory subscription gate
    # Linkni-кнопки — в конце списка, в общем ряду по 2
    buttons.extend(_linkni_buttons())
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]

    rows.append([InlineKeyboardButton(
        text="Проверить",
        callback_data="piarflow:check", icon_custom_emoji_id=EMOJI['check_btn'].split('"')[1], style='success'
    )])

    # Linkni показы — для статистики «Выдано»
    for u in sponsor_linkni.links_for_bot(BOT_NAME):
        try:
            await sponsors_core_db.record_shown(BOT_NAME, user_id, "linkni", u, "list")
        except Exception:
            pass

    return InlineKeyboardMarkup(inline_keyboard=rows)


async def init_db():
    global CHANNELS, ORDER_CHANNELS
    await init_own_sponsors_db()
    async with connect_db() as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                welcome_sent INTEGER DEFAULT 0,
                balance INTEGER DEFAULT 0,
                opening INTEGER DEFAULT 0,
                referrer_id INTEGER,
                active_message_id INTEGER DEFAULT NULL,
                total_replenishment INTEGER DEFAULT 0,
                withdrawal INTEGER DEFAULT 0,
                total_gifts_cost INTEGER DEFAULT 0,
                default_throws INTEGER DEFAULT 0,
                premium_throws INTEGER DEFAULT 0,
                free_throws INTEGER DEFAULT 0,
                nft_throws INTEGER DEFAULT 0,
                nft_premium_throws INTEGER DEFAULT 0,
                registration_date TEXT DEFAULT CURRENT_TIMESTAMP,
                profile_bonus_available_ts INTEGER DEFAULT 0,
                profile_bonus_active INTEGER DEFAULT 0,
                profile_bonus_returned INTEGER DEFAULT 0,
                profile_bonus_was_removed INTEGER DEFAULT 0,
                last_profile_bonus INTEGER DEFAULT 0,
                profile_bonus_enabled INTEGER DEFAULT 0,
                sponsor_checked_until INTEGER DEFAULT 0,
                promo_stars INTEGER DEFAULT 0,
                promo_free_throws INTEGER DEFAULT 0,
                promo_activations INTEGER DEFAULT 0,
                referals INTEGER DEFAULT 0,
                ref_free_throws INTEGER DEFAULT 0,
                games_played INTEGER DEFAULT 0,
                activity_bonus_claimed INTEGER DEFAULT 0,
                activity_bonus_max_claimed INTEGER DEFAULT 0,
                sponsor_links TEXT DEFAULT '[]',
                piarflow_links TEXT DEFAULT '[]',
                pending_sponsor_links TEXT DEFAULT '[]',
                unsubscribed_links TEXT DEFAULT '[]',
                sponsor_subscribed_at TEXT DEFAULT '{}',
                sponsor_statuses TEXT DEFAULT '{}',
                sponsor_penalty_notified INTEGER DEFAULT 0,
                sponsors_total INTEGER DEFAULT 0,
                sponsors_active INTEGER DEFAULT 0,
                sponsors_completed INTEGER DEFAULT 0,
                sponsors_unsubscribed INTEGER DEFAULT 0,
                sponsors_returned INTEGER DEFAULT 0,
                sponsors_not_counted INTEGER DEFAULT 0,
                 own_unsubscribed INTEGER DEFAULT 0,
                 own_returned INTEGER DEFAULT 0,
                 ref_notifications_enabled INTEGER DEFAULT 1,
                 own_reward_given INTEGER DEFAULT 0,
                 own_subscribed_at INTEGER DEFAULT 0,
                 own_24h_completed INTEGER DEFAULT 0,
                 own_total INTEGER DEFAULT 0,
                 own_counted_links TEXT DEFAULT '[]'
        )
        ''')

        await db.execute("""
        CREATE TABLE IF NOT EXISTS hearts_daily_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            created_at INTEGER,

            users INTEGER DEFAULT 0,
            referrals INTEGER DEFAULT 0,

            replenishment INTEGER DEFAULT 0,
            withdrawal INTEGER DEFAULT 0,
            total_gifts_cost INTEGER DEFAULT 0,
            games INTEGER DEFAULT 0,
            wins INTEGER DEFAULT 0,
            losses INTEGER DEFAULT 0,

            free_throws INTEGER DEFAULT 0,
            default_throws INTEGER DEFAULT 0,
            premium_throws INTEGER DEFAULT 0,
            nft_throws INTEGER DEFAULT 0,
            nft_premium_throws INTEGER DEFAULT 0,

            profile_received INTEGER DEFAULT 0,
            profile_removed INTEGER DEFAULT 0,
            profile_returned INTEGER DEFAULT 0,
            profile_active INTEGER DEFAULT 0,

            promo_activations INTEGER DEFAULT 0,
            promo_users INTEGER DEFAULT 0,
            promo_stars INTEGER DEFAULT 0,
            promo_free_throws INTEGER DEFAULT 0
        )
        """)
        # Миграция: добавляем недостающие колонки если их нет
        for col, col_type, default in [
            ("language", "TEXT", "'ru'"),
            ("feed_type", "TEXT", "'girl'"),
            ("ref_notify", "INTEGER", "1"),
        ]:
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type} DEFAULT {default}")
            except Exception:
                pass
        await db.commit()

        # Таблица для трекинга игр от рефералов
        await db.execute('''
            CREATE TABLE IF NOT EXISTS ref_games_tracking (
                referrer_id INTEGER NOT NULL,
                referee_id INTEGER NOT NULL,
                games_count INTEGER DEFAULT 0,
                last_checked INTEGER DEFAULT 0,
                PRIMARY KEY (referrer_id, referee_id),
                FOREIGN KEY(referrer_id) REFERENCES users(user_id),
                FOREIGN KEY(referee_id) REFERENCES users(user_id)
            )
        ''')

        # Миграция: добавляем notification_3_given если его нет
        cur = await db.execute("PRAGMA table_info(ref_games_tracking)")
        columns = [row[1] for row in await cur.fetchall()]
        if 'notification_3_given' not in columns:
            await db.execute('ALTER TABLE ref_games_tracking ADD COLUMN notification_3_given INTEGER DEFAULT 0')

        # Миграция: добавляем ref_notifications_enabled если его нет
        cur = await db.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in await cur.fetchall()]
        if 'ref_notifications_enabled' not in columns:
            await db.execute('ALTER TABLE users ADD COLUMN ref_notifications_enabled INTEGER DEFAULT 1')
        for col in ("ref_earned", "completed_count", "activity_bonus_active", "activity_bonus_claimed", "activity_bonus_streak", "ref_throws_granted"):
            if col not in columns:
                try:
                    await db.execute(f'ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0')
                except Exception:
                    pass

        # Миграция task_id/target для own_sponsors — в sponsors_core.own.init_dbs().

        # Миграция: добавляем task_id в subscription_stats если его нет
        cur = await db.execute("PRAGMA table_info(subscription_stats)")
        columns = [row[1] for row in await cur.fetchall()]
        if 'task_id' not in columns:
            await db.execute('ALTER TABLE subscription_stats ADD COLUMN task_id INTEGER DEFAULT 0')

        # Миграция: добавляем active_msg_id если его нет (для админ-панели)
        cur = await db.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in await cur.fetchall()]
        if 'active_msg_id' not in columns:
            try:
                await db.execute('ALTER TABLE users ADD COLUMN active_msg_id INTEGER DEFAULT 0')
            except Exception:
                pass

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

        # Миграция: создаем own_subscription_history если её нет
        cur = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='own_subscription_history'")
        if not await cur.fetchone():
            await db.execute('''
                CREATE TABLE own_subscription_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    task_id INTEGER DEFAULT 0,
                    channel_id INTEGER DEFAULT 0,
                    action TEXT NOT NULL,
                    timestamp INTEGER DEFAULT 0,
                    FOREIGN KEY(user_id) REFERENCES users(user_id)
                )
            ''')
        else:
            # Миграция: добавляем channel_id если его нет
            cur = await db.execute("PRAGMA table_info(own_subscription_history)")
            columns = [row[1] for row in await cur.fetchall()]
            if 'channel_id' not in columns:
                await db.execute("ALTER TABLE own_subscription_history ADD COLUMN channel_id INTEGER DEFAULT 0")
            if 'created_at' not in columns:
                await db.execute("ALTER TABLE own_subscription_history ADD COLUMN created_at INTEGER DEFAULT 0")
            if 'timestamp' in columns and 'created_at' in columns:
                # Переносим данные из timestamp в created_at если created_at пустой
                await db.execute(
                    "UPDATE own_subscription_history SET created_at = timestamp WHERE created_at = 0 AND timestamp != 0")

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

        # Таблица для учёта выигранных подарков (для фильтра топа «Заработано» по периодам)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS gift_wins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                created_at INTEGER DEFAULT 0,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            )
        ''')

        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_gift_wins_time ON gift_wins(created_at)
        ''')

        # Таблица для учёта всех сыгранных игр (бесплатные и платные) — для топа «Игры» по периодам
        await db.execute('''
            CREATE TABLE IF NOT EXISTS games_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                played_at INTEGER NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            )
        ''')

        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_games_log_time ON games_log(played_at)
        ''')

        # Таблица для хранения промокодов
        await db.execute('''
            CREATE TABLE IF NOT EXISTS promo_codes (
                code TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                amount INTEGER NOT NULL,
                activations INTEGER NOT NULL,
                expires_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Журнал начислений за топ игроков (защита от повторного начисления в один день)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS top_prize_log (
                day TEXT PRIMARY KEY,
                awarded_at INTEGER DEFAULT 0
            )
        ''')

        # Журнал звёзд, начисленных за топ-5 (для топа «Заработано» по неделе/месяцу/все время)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS top_rewards_log (
                day TEXT NOT NULL,
                category TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                stars INTEGER NOT NULL DEFAULT 0,
                awarded_at INTEGER DEFAULT 0,
                PRIMARY KEY (day, category, user_id)
            )
        ''')

        # Таблица для хранения информации о использованных промокодах
        await db.execute('''
            CREATE TABLE IF NOT EXISTS used_promo_codes (
                user_id INTEGER,
                code TEXT,
                used_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, code),
                FOREIGN KEY(user_id) REFERENCES users(user_id),
                FOREIGN KEY(code) REFERENCES promo_codes(code)
            )
        ''')

        # Колонки условий промокода (NULL = без условия)
        cur = await db.execute("PRAGMA table_info(promo_codes)")
        existing_promo_cols = {row[1] for row in await cur.fetchall()}
        for col_name, col_def in (
                ("condition_type", "TEXT DEFAULT NULL"),
                ("condition_value", "INTEGER DEFAULT 0"),
        ):
            if col_name not in existing_promo_cols:
                try:
                    await db.execute(f"ALTER TABLE promo_codes ADD COLUMN {col_name} {col_def}")
                except Exception:
                    pass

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

        # subscription_stats
        await db.execute("""
        CREATE TABLE IF NOT EXISTS subscription_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            action TEXT NOT NULL,
            created_at INTEGER DEFAULT 0,
            link TEXT DEFAULT ''
        );
        """)
        # Миграция: колонка link (привязка события к конкретной ссылке-спонсору)
        cur = await db.execute("PRAGMA table_info(subscription_stats)")
        existing_stats_cols = {row[1] for row in await cur.fetchall()}
        if "link" not in existing_stats_cols:
            try:
                await db.execute("ALTER TABLE subscription_stats ADD COLUMN link TEXT DEFAULT ''")
            except Exception:
                pass
        # Миграция: колонка task_id
        if "task_id" not in existing_stats_cols:
            try:
                await db.execute("ALTER TABLE subscription_stats ADD COLUMN task_id INTEGER DEFAULT 0")
            except Exception:
                pass
                pass

        # Штраф за снятую приписку (бонус за активность)
        await db.execute("""
        CREATE TABLE IF NOT EXISTS bio_penalty (
            user_id INTEGER PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'none',
            warning_ts INTEGER DEFAULT 0,
            deadline INTEGER DEFAULT 0,
            message_id INTEGER DEFAULT 0,
            penalty_ts INTEGER DEFAULT 0
        );
        """)
        # Миграция: время штрафа (для статистики за 24 часа)
        cur = await db.execute("PRAGMA table_info(bio_penalty)")
        existing_bp_cols = {row[1] for row in await cur.fetchall()}
        if "penalty_ts" not in existing_bp_cols:
            try:
                await db.execute("ALTER TABLE bio_penalty ADD COLUMN penalty_ts INTEGER DEFAULT 0")
            except Exception:
                pass

        await db.execute("""
        CREATE TABLE IF NOT EXISTS withdrawal_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER DEFAULT 0,
            created_at INTEGER DEFAULT 0
        );
        """)

        # Надёжное добавление колонок через PRAGMA
        cur = await db.execute("PRAGMA table_info(users)")
        existing_cols = {row[1] for row in await cur.fetchall()}
        needed_cols = {
            "sponsor_subscribed_at": "TEXT DEFAULT '{}'",
            "sponsor_statuses": "TEXT DEFAULT '{}'",
            "sponsor_penalty_notified": "INTEGER DEFAULT 0",
            "activity_bonus_claimed": "INTEGER DEFAULT 0",
            "activity_bonus_max_claimed": "INTEGER DEFAULT 0",
            "promo_free_throws": "INTEGER DEFAULT 0",
            "referals": "INTEGER DEFAULT 0",
            "games_played": "INTEGER DEFAULT 0",
            "activity_streak": "INTEGER DEFAULT 0",
            "activity_streak_date": "TEXT DEFAULT ''",
            "profile_bonus_enabled": "INTEGER DEFAULT 0",
            "sponsors_completed_links": "TEXT DEFAULT '[]'",
            "ref_bonus_given": "INTEGER DEFAULT 0",
            "sponsors_not_counted": "INTEGER DEFAULT 0",
            "sponsors_active_not_counted": "INTEGER DEFAULT 0",
            "sponsors_unsubscribed_free": "INTEGER DEFAULT 0",
            "own_unsubscribed": "INTEGER DEFAULT 0",
            "own_returned": "INTEGER DEFAULT 0",
            "own_reward_given": "INTEGER DEFAULT 0",
            "own_subscribed_at": "INTEGER DEFAULT 0",
            "own_24h_completed": "INTEGER DEFAULT 0",
            "own_active": "INTEGER DEFAULT 0",
            "own_total": "INTEGER DEFAULT 0",
            "own_counted_links": "TEXT DEFAULT '[]'",
            "completed_count": "INTEGER DEFAULT 0",
        }
        for col_name, col_def in needed_cols.items():
            if col_name not in existing_cols:
                try:
                    await db.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")
                except Exception:
                    pass
        # Бонус за активность: activity_bonus_max_claimed = максимальная серия,
        # на которой пользователь реально забирал бонус. Для существующих юзеров
        # бэкфиллим из текущей серии тех, кто уже получил бонус сегодня.
        try:
            await db.execute("""
                UPDATE users SET activity_bonus_max_claimed =
                    MAX(COALESCE(activity_bonus_max_claimed, 0), activity_streak)
                WHERE activity_bonus_claimed = 1 AND COALESCE(activity_streak, 0) > 0
            """)
            await db.commit()
        except Exception:
            pass

        # Миграция: activity_bonus_was_removed колонка для отслеживания снятия бонуса за активность
        try:
            cursor = await db.execute("PRAGMA table_info(users)")
            existing_cols = {row[1] for row in await cursor.fetchall()}
            if "activity_bonus_was_removed" not in existing_cols:
                await db.execute("ALTER TABLE users ADD COLUMN activity_bonus_was_removed INTEGER DEFAULT 0")
                await db.commit()
        except Exception:
            pass

        # OWN-спонсоры: общая БД через ядро (init + первичная загрузка кеша).
        await init_own_sponsors_db()
        CHANNELS, ORDER_CHANNELS = await own_core.load_all(BOT_NAME)

        # Синхронизация own_active для существующих пользователей: кто хоть раз
        # подписывался на свои каналы (own_reward_given/own_subscribed_at) или уже
        # выполнил их (own_24h_completed) — сейчас подписан на все, кроме случаев
        # активного штрафа по своим каналам (открытый канал отписан,
        # закрытый «на доверии» остаётся).
        try:
            await db.execute("""
                UPDATE users SET own_active = CASE
                    WHEN unsubscribed_links LIKE '%__own_channels__%' THEN ?
                    WHEN own_24h_completed = 1 THEN ?
                    WHEN own_subscribed_at > 0 THEN ?
                    WHEN own_reward_given = 1 THEN ?
                    WHEN sponsors_total > 0 THEN ?
                    ELSE own_active
                END
            """, (max(0, len(CHANNELS) - 1), len(CHANNELS), len(CHANNELS), len(CHANNELS), len(CHANNELS)))
            await db.commit()
        except Exception:
            pass

        # own_total: кто уже выполнил задание на свои каналы (награда выдана и
        # подписка подтверждена) — засчитываем это выполнение в «Всего», помечаем
        # каналы посчитанными (чтобы следующая проверка не начислила повторно) и
        # пишем 'completed' в subscription_stats (для «Выполнено заданий» и топа).
        try:
            cur = await db.execute("""
                SELECT user_id, own_subscribed_at FROM users
                WHERE own_reward_given = 1 AND own_subscribed_at > 0
                  AND (own_total = 0 OR own_counted_links IS NULL OR own_counted_links = '[]')
            """)
            own_backfill = await cur.fetchall()
            if own_backfill:
                own_channels_json = json.dumps([c["chat_id"] for c in CHANNELS], ensure_ascii=False)
                for uid, subscribed_at in own_backfill:
                    await db.execute(
                        "UPDATE users SET own_total = ?, own_counted_links=? WHERE user_id=?",
                        (len(CHANNELS), own_channels_json, uid)
                    )
                    for ch in CHANNELS:
                        await db.execute(
                            "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'own', 'completed', ?)",
                            (uid, ch["chat_id"], subscribed_at)
                        )
                await db.commit()
        except Exception:
            pass


async def add_to_queue(payload: dict):
    async with connect_db() as db:
        await db.execute(
            "INSERT INTO channel_queue (payload, status) VALUES (?, 0)",
            (json.dumps(payload, ensure_ascii=False),)
        )
        await db.commit()


SPONSOR_HOLD_SECONDS = 86400
SPONSOR_PENALTY_CHECK_INTERVAL = 30
OWN_CHANNELS_PENALTY_KEY = "__own_channels__"
OWN_ORDER_REWARD_THROWS = 1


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


def _is_own_channel_id(value) -> bool:
    """True для числовых chat_id (канал/группа), False для ботов (@username)."""
    return own_core.is_channel_id(value)


async def init_own_sponsors_db():
    """Схемы общих БД own_sponsors.db + own_orders.db (ядро own_core)."""
    await own_core.init_dbs()


async def load_own_sponsors():
    """Перечитывает own-спонсоров + заказы из общих БД в кеш CHANNELS + ORDER_CHANNELS (ядро)."""
    global CHANNELS, ORDER_CHANNELS
    CHANNELS, ORDER_CHANNELS = await own_core.load_all(BOT_NAME)


async def check_piarflow_subscriptions(user_id: int, links: list) -> list:
    """Wrapper for backward compatibility - use sponsor_integration instead."""
    if not links:
        return []
    statuses = await sponsor_integration.check_user_subscriptions(user_id, links)
    return [{"link": url, "status": status} for url, status in statuses.items()]


async def check_own_channels_subscription(bot: Bot, user_id: int) -> tuple[bool, int]:
    """True если подписан на все проверяемые (check=True) каналы. Ошибки проверки не считаются отпиской. (ядро)"""
    ok, unsub, checked = await own_core.check_subscriptions_detail(bot, user_id, CHANNELS)
    if checked:
        await own_core.record_subs(BOT_NAME, user_id, checked, unsub)
    return ok, len(unsub)


async def get_unsubscribed_own_channels(bot: Bot, user_id: int) -> list:
    """Возвращает список OWN-каналов, на которые пользователь НЕ подписан (check=True и chat_id валидный).
    Ошибки проверки (нет прав админа, приватный канал) — не показываем канал."""
    unsubscribed = []
    for ch in CHANNELS:
        if not ch.get("check", True) or not _is_own_channel_id(ch.get("chat_id")):
            continue
        try:
            member = await bot.get_chat_member(
                chat_id=int(ch["chat_id"]),
                user_id=user_id,
            )
            if member.status not in ("member", "administrator", "creator"):
                unsubscribed.append(ch)
        except Exception:
            # Если ошибка проверки (нет прав админа, приватный канал) — не считаем отпиской, не показываем
            pass
    return unsubscribed


async def own_channels_completed(user_id: int) -> bool:
    async with connect_db() as db:
        cur = await db.execute("SELECT own_24h_completed FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
    return bool(row and row[0])


async def get_available_own_channels(user_id: int) -> list:
    """Возвращает список own каналов, которые доступны для пользователя с учетом лимита target."""
    available = []
    async with connect_db() as db:
        for ch in CHANNELS:
            task_id = ch.get("task_id", 0)
            target = ch.get("target", 0)

            if task_id == 0 or target == 0:
                available.append(ch)
                continue

            cur = await db.execute(
                "SELECT COUNT(*) FROM subscription_stats WHERE user_id=? AND task_id=? AND action='completed'",
                (user_id, task_id)
            )
            current_count = (await cur.fetchone())[0] or 0

            if current_count < target:
                available.append(ch)

    return available


async def own_channel_buttons(bot: Bot, user_id: int) -> list:
    """Свои каналы для клавиатуры.
    Закрытый канал (check=False — отписку нельзя отследить) всегда показывается
    вместе с проверяемыми каналами, но только пока есть неподписанный проверяемый канал."""
    buttons = []
    trackable_unsubscribed = False
    available_channels = await get_available_own_channels(user_id)
    for ch in available_channels:
        if not ch.get("check", True) or not _is_own_channel_id(ch.get("chat_id")):
            continue
        if await is_subscribed_one(bot, user_id, ch["chat_id"]):
            continue
        trackable_unsubscribed = True
        buttons.append(ch)
    if trackable_unsubscribed:
        for ch in available_channels:
            if ch.get("check", True) and _is_own_channel_id(ch.get("chat_id")):
                continue
            buttons.append(ch)
    # Заказы: показываем, пока юзер не подписан — в т.ч. повтор после отписки (штраф).
    # Доверие (check=0): отписку не видим — прячем при наличии слота.
    for ch in ORDER_CHANNELS:
        try:
            if not ch.get("check", True) or not _is_own_channel_id(ch.get("chat_id")):
                if await order_sub_status(ch["order_id"], user_id) is None:
                    buttons.append(ch)
            elif not await is_subscribed_one(bot, user_id, ch["chat_id"]):
                buttons.append(ch)
        except Exception:
            continue
    return buttons


async def own_subscribed_channel_ids(bot: Bot, user_id: int) -> set:
    """Свои каналы, на которые юзер сейчас подписан.
    Каналы check=False (закрытые, отписку нельзя отследить) засчитываются по доверию,
    но только если все проверяемые (check=True) каналы подписаны — как в own_channel_buttons."""
    subscribed = set()
    trackable_ok = True
    available_channels = await get_available_own_channels(user_id)
    for ch in available_channels:
        if not ch.get("check", True) or not _is_own_channel_id(ch.get("chat_id")):
            continue
        if await is_subscribed_one(bot, user_id, ch["chat_id"]):
            subscribed.add(ch["chat_id"])
        else:
            trackable_ok = False
    if trackable_ok:
        for ch in available_channels:
            if ch.get("check", True) and _is_own_channel_id(ch.get("chat_id")):
                continue
            subscribed.add(ch["chat_id"])
    # Заказы (пул own_orders): подписанные заказные каналы тоже считаем своими.
    # Заказы check=0 (доверие) попадают в набор только при trackable_ok — как base.
    for ch in ORDER_CHANNELS:
        cid = ch.get("chat_id")
        if not ch.get("check", True) and not trackable_ok:
            continue
        if cid in subscribed:
            continue
        if ch.get("check", True) and _is_own_channel_id(cid):
            if await is_subscribed_one(bot, user_id, cid):
                subscribed.add(cid)
        elif not ch.get("check", True):
            subscribed.add(cid)
    return subscribed


async def init_own_orders():
    """Схема own_orders.db — в own_core.init_dbs()."""
    await own_core.init_dbs()


async def load_own_orders_cache() -> list:
    """Активные заказы со свободными слотами — кеш ORDER_CHANNELS (ядро own_core)."""
    return await own_core.load_orders()


async def order_sub_status(order_id: int, user_id: int):
    return await own_core.order_sub_status(order_id, user_id)


async def check_order_slots(bot: Bot, user_id: int) -> tuple:
    """(ok, new_violation): ok=False — юзер отписался от канала активного заказа.
    Факт нарушения — own_core; флаг нового штрафа — users.sponsor_penalty_notified."""
    if not ORDER_CHANNELS:
        return True, False
    violated = await own_core.check_order_violation(bot, user_id)
    if not violated:
        return True, False
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT sponsor_penalty_notified FROM users WHERE user_id=?",
            (user_id,)
        )
        row = await cur.fetchone()
    return False, not (row and row[0])


async def sync_order_holds(bot: Bot, user_id: int, subscribed: set):
    """Резервирует слот (hold) под каждый активный заказ (ядро own_core)."""
    await own_core.sync_order_holds(bot, user_id, subscribed, ORDER_CHANNELS, BOT_NAME)


async def process_order_holds(bot: Bot, user_id: int, now: int) -> bool:
    """Холд заказов одного юзера (ядро own_core): released/confirmed/completed."""
    return await own_core.process_order_holds(bot, user_id, now)


async def own_orders_loop():
    """Фон пула заказов (ядро): подтверждение/освобождение холдов + дозадача наград."""
    while True:
        try:
            now = int(time.time())
            for uid in await own_core.held_user_ids():
                await process_order_holds(bot, uid, now)
                await asyncio.sleep(0.05)
            # Дозадача наград: юзер получает награду СРАЗУ при подписке (sync_order_holds);
            # этот проход повторяет, если начисление там не удалось (флаг остался 0).
            for oid, uid, _b in await own_core.pending_order_rewards(BOT_NAME):
                try:
                    async with connect_db() as udb:
                        await udb.execute(
                            "UPDATE users SET promo_free_throws=promo_free_throws+? WHERE user_id=?",
                            (OWN_ORDER_REWARD_THROWS, uid)
                        )
                        await udb.commit()
                    await own_core.mark_order_rewarded(oid, uid, BOT_NAME)
                except Exception:
                    continue
            await load_own_sponsors()
        except Exception as e:
            print("own_orders_loop failed:", e)
        await asyncio.sleep(180)


async def count_new_own_subscriptions(bot: Bot, user_id: int, subscribed: set = None) -> int:
    """Добавляет во «Всего» (own_total) новые подтверждённые подписки на свои каналы.
    С учетом task_id и target: проверяет лимит для каждого задания отдельно.
    +1 за каждый канал (уникальный пользователь × канал), как в PIARFLOW.
    Повторная подписка после отписки не пересчитывается.
    Каждая новая подтверждённая подписка пишется в subscription_stats
    (action='completed'), чтобы попадать в «Выполнено заданий» и топ «Задания».
    Если передан предподсчитанный set подписанных каналов — повторно не проверяем."""
    try:
        if subscribed is None:
            subscribed = await own_subscribed_channel_ids(bot, user_id)
        if not subscribed:
            return 0
        async with connect_db() as db:
            cur = await db.execute(
                "SELECT own_counted_links, own_total, own_subscribed_at FROM users WHERE user_id=?",
                (user_id,)
            )
            row = await cur.fetchone()
            if not row:
                return 0
            counted = set(parse_json_list(row[0]) if row[0] else [])
            new = subscribed - counted
            if not new:
                return 0

            added_count = 0
            subscribed_at = row[2] or 0
            event_ts = subscribed_at if subscribed_at > 0 else int(time.time())

            for ch_id in new:
                task_id = 0
                target = 0
                for ch in CHANNELS:
                    if ch["chat_id"] == ch_id:
                        task_id = ch.get("task_id", 0)
                        target = ch.get("target", 0)
                        break

                if task_id == 0 or target == 0:
                    added_count += 1
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, link, type, action, created_at, task_id) VALUES (?, ?, 'own', 'completed', ?, ?)",
                        (user_id, ch_id, event_ts, task_id)
                    )
                    continue

                cur_task = await db.execute(
                    "SELECT COUNT(*) FROM subscription_stats WHERE user_id=? AND task_id=? AND action='completed'",
                    (user_id, task_id)
                )
                current_count = (await cur_task.fetchone())[0] or 0

                if current_count < target:
                    added_count += 1
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, link, type, action, created_at, task_id) VALUES (?, ?, 'own', 'completed', ?, ?)",
                        (user_id, ch_id, event_ts, task_id)
                    )

            if added_count > 0:
                merged = counted | subscribed
                await db.execute(
                    "UPDATE users SET own_total = own_total + ?, own_counted_links=? WHERE user_id=?",
                    (added_count, json.dumps(list(merged), ensure_ascii=False), user_id)
                )
                await db.commit()

            return added_count
    except Exception:
        return 0


async def award_own_channels_reward(bot: Bot, user_id: int) -> int:
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT own_reward_given, sponsor_penalty_notified, unsubscribed_links FROM users WHERE user_id=?",
            (user_id,)
        )
        row = await cur.fetchone()
    if not row:
        return 0
    own_reward_given = row[0] or 0
    penalty_notified = row[1] or 0
    unsub_links = parse_json_list(row[2]) if row[2] else []
    if own_reward_given:
        return 0
    if penalty_notified or OWN_CHANNELS_PENALTY_KEY in unsub_links:
        return 0
    my_ok, own_unsub_n = await check_own_channels_subscription(bot, user_id)
    if not my_ok:
        return 0
    own_count = len(CHANNELS)
    if own_count == 0:
        return 0
    bonus = own_count * 1
    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET promo_free_throws=promo_free_throws+?, own_reward_given=1, own_subscribed_at=?, own_active=? WHERE user_id=?",
            (bonus, int(time.time()), own_count, user_id)
        )
        await db.commit()
    return bonus


def extract_links_by_status(sponsors_data: list, statuses: set) -> list:
    return list(dict.fromkeys(
        s["link"] for s in sponsors_data
        if s.get("link") and s.get("status") in statuses
    ))


def render_subscription_stats(pf_total, pf_active, pf_completed, pf_not_counted, pf_unsub, pf_returned,
                              own_total, own_active, own_completed, own_not_counted, own_unsub, own_returned,
                              pf_unsub_free=0, pf_active_subscribed=0, pf_active_not_counted=0,
                              show_penalty=True, block="both") -> str:
    # «Реальные штрафы» — накопительный баланс неотвеченных отписок (со штрафом - вернул).
    # Поля «всего», «без штрафа», «со штрафом», «вернул» — история и не уменьшаются.
    pf_real_penalty = max(0, (pf_unsub or 0) - (pf_returned or 0))
    own_real_penalty = max(0, (own_unsub or 0) - (own_returned or 0))
    # «Без штрафа» — подтверждённые отписки от not_counted-спонсоров (счётчик sponsors_unsubscribed_free).
    # «Нот каунтед» во «Всего» — не засчитанные спонсоры (выдано, но не засчитано).
    pf_total_subscribed = max(0, (pf_total or 0) - (pf_not_counted or 0))
    pf_total_unsub = (pf_unsub or 0) + (pf_unsub_free or 0)
    pf_penalty_block = (
        f"Отписки: {pf_total_unsub}\n"
        f"  ├─ Без штрафа: {pf_unsub_free}\n"
        f"  ├─ Со штрафом: {pf_unsub}\n"
        f"  ├─ Вернул: {pf_returned}\n"
        f"  └─ Активные штрафы: {pf_real_penalty}\n\n"
    ) if show_penalty else ""
    own_block = (
        f"{EMOJI['total']} ПОДПИСКИ OWN\n"
        f"Всего: {own_total}\n"
        f"  ├─ Активные: {own_active}\n"
        f"  ├─ Not counted: {own_not_counted or 0}\n"
        f"  └─ выполнено: {own_completed}\n"
    )
    if show_penalty:
        own_block += (
            f"\nОтписки: {own_unsub}\n"
            f"  ├─ Вернул: {own_returned}\n"
            f"  └─ Активные штрафы: {own_real_penalty}"
        )
    else:
        own_block = own_block.rstrip("\n")
    pf_block = (
        f"{EMOJI['total']} ПОДПИСКИ PIARFLOW\n"
        f"Всего: {pf_total}\n"
        f"  ├─ Subscribed: {pf_total_subscribed}\n"
        f"  └─ Not counted: {pf_not_counted or 0}\n\n"
        f"Подписки: {pf_active}\n"
        f"  ├─ Активные Subscribed: {pf_active_subscribed}\n"
        f"  ├─ Активные Not counted: {pf_active_not_counted}\n"
        f"  └─ выполнено: {pf_completed}\n\n"
        f"{pf_penalty_block}"
    )
    if block == "pf":
        return f"<b>{pf_block.rstrip()}</b>"
    if block == "own":
        return f"<b>{own_block}</b>"
    return f"<b>{pf_block}{own_block}</b>"


async def format_subscription_stats_block(bot, user_id: int) -> str:
    # Подписки на спонсоров всех сервисов из sponsors.db (own не считается)
    st = await user_sponsor_stats("hearts", user_id)

    # Сайд-эффект: актуализируем users.own_active и события own-подписок
    # (нужно для доступа/штрафов по обязательным каналам).
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT own_completed, own_active FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
    own_completed = row[0] if row else 0
    own_active_db = row[1] if row else 0
    try:
        subscribed = await own_subscribed_channel_ids(bot, user_id)
        await count_new_own_subscriptions(bot, user_id, subscribed)
    except Exception:
        subscribed = set()
    if own_completed:
        own_active = len(subscribed) if subscribed else len(CHANNELS)
    else:
        own_active = len(subscribed)
    if own_active != (own_active_db or 0):
        async with connect_db() as db:
            await db.execute("UPDATE users SET own_active=? WHERE user_id=?", (own_active, user_id))
            await db.commit()

    rows = [
        _adm_row('Всего', f'{st["total"]:,}'),
        _adm_row('Активные', f'{st["active"]:,}'),
        _adm_row('Отписки', f'{st["unsubscribed"]:,}'),
        _adm_row('Вернул', f'{st["returned"]:,}'),
        _adm_row('Активные штрафов', f'{st["active_penalties"]:,}'),
    ]
    sec_main = _adm_sec(f'{EMOJI["total"]} ПОДПИСКИ СПОНСОРЫ', '', rows)

    svc = dict(st["by_source"])
    order = sorted(SERVICES, key=lambda s: -svc.get(s, 0)) + \
        sorted((s for s in svc if s not in SERVICES), key=lambda s: -svc[s])
    svc_rows = [
        _adm_row(SERVICES.get(src, {}).get("name", src.upper()), f'{svc.get(src, 0):,}')
        for src in order
    ]
    return sec_main + "\n\n" + _adm_sec('ПО СЕРВИСАМ', '', svc_rows)


async def process_24h_completions(db, user_id: int, now: int) -> int:
    cur = await db.execute(
        """
        SELECT sponsor_links, sponsors_completed_links, sponsor_subscribed_at, sponsor_statuses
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
    statuses_dict = parse_json_dict(row[3])

    newly_completed = []
    removed_from_active = []
    removed_not_counted = 0

    for link in active_links:
        if link in completed_links:
            continue
        ts = subscribed_at.get(link)
        if ts and now - int(ts) >= SPONSOR_HOLD_SECONDS:
            status = statuses_dict.get(link, "")
            if status == "subscribed":
                newly_completed.append(link)
                statuses_dict[link] = "completed"
            else:
                removed_from_active.append(link)
                if status == "not_counted":
                    removed_not_counted += 1

    if not newly_completed and not removed_from_active:
        return 0

    updated_completed = completed_links + newly_completed
    updated_active = [l for l in active_links if l not in removed_from_active]

    await db.execute(
        """
        UPDATE users
        SET
            sponsors_completed = sponsors_completed + ?,
            sponsors_active = MAX(0, sponsors_active - ?),
            sponsors_active_not_counted = MAX(0, sponsors_active_not_counted - ?),
            sponsors_completed_links = ?,
            sponsor_links = ?,
            sponsor_statuses = ?
        WHERE user_id = ?
        """,
        (
            len(newly_completed),
            len(newly_completed) + len(removed_from_active),
            removed_not_counted,
            json.dumps(updated_completed, ensure_ascii=False),
            json.dumps(updated_active, ensure_ascii=False),
            json.dumps(statuses_dict, ensure_ascii=False),
            user_id,
        ),
    )
    for link in newly_completed:
        await db.execute(
            """
            INSERT INTO subscription_stats (user_id, link, type, action, created_at)
            VALUES (?, ?, 'piarflow', 'completed', ?)
            """,
            (user_id, link, now),
        )
    return len(newly_completed)


async def process_own_channels_completion(db, bot, user_id: int, now: int):
    """Свои каналы: через 24ч непрерывной подписки уходят в выполненные.
    Легаси (own_subscribed_at=0) завершаются сразу, если сейчас подписаны."""
    cur = await db.execute(
        "SELECT own_reward_given, own_subscribed_at, own_24h_completed FROM users WHERE user_id=?",
        (user_id,)
    )
    row = await cur.fetchone()
    if not row:
        return
    own_reward_given, own_subscribed_at, own_24h_completed = row
    if own_24h_completed or not own_reward_given:
        return
    if own_subscribed_at and now - own_subscribed_at < SPONSOR_HOLD_SECONDS:
        return
    try:
        my_ok, _ = await check_own_channels_subscription(bot, user_id)
    except Exception:
        my_ok = False
    if my_ok:
        await db.execute(
            "UPDATE users SET own_24h_completed=1, own_subscribed_at=? WHERE user_id=?",
            (now, user_id)
        )


async def detect_sponsor_violations(bot: Bot, user_id: int, sponsor_links_json: str, piarflow_links_json: str,
                                    known_unsubscribed_json: str, sponsor_statuses_json: str = "{}") -> dict:
    # Штраф не должен приходить, если у пользователя никогда не было спонсоров
    async with connect_db() as db:
        cur = await db.execute("SELECT sponsors_total, own_reward_given FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
    if row and row[0] == 0 and not row[1]:
        # Никогда не было спонсоров - никаких проверок и штрафов
        return {"has_violation": False, "is_new_violation": False, "remaining_sponsors": [], "show_my_channels": False}

    if await own_channels_completed(user_id):
        my_ok = True
    else:
        my_ok, _ = await check_own_channels_subscription(bot, user_id)
    order_ok, order_new = await check_order_slots(bot, user_id)
    known_set = set(parse_json_list(known_unsubscribed_json))
    # Штраф применяется только к активным спонсорам (в sponsor_links).
    # Pending-спонсоры (выданные, но ещё не проверенные) тут не участвуют.
    links = parse_json_list(sponsor_links_json)
    statuses_dict = parse_json_dict(sponsor_statuses_json)
    # not_counted-линки мертвы — не проверяем и не учитываем в нарушениях
    links = [l for l in links if statuses_dict.get(l) != "not_counted"]

    det = await sponsor_detect.check_links(sponsor_integration, user_id, links, statuses_dict)
    status_map = det["status_map"]
    pf_unsubscribed = det["penalty_unsub"]
    free_unsubscribed = det["free_unsub"]
    remaining = [{"link": l} for l in pf_unsubscribed]
    new_pf = [l for l in pf_unsubscribed if l not in known_set]
    own_new = not my_ok and OWN_CHANNELS_PENALTY_KEY not in known_set
    new_unsub = new_pf[:]
    if own_new:
        new_unsub.append(OWN_CHANNELS_PENALTY_KEY)
    return {
        "has_violation": not my_ok or not order_ok or bool(pf_unsubscribed),
        "is_new_violation": own_new or order_new or bool(new_pf),
        "remaining_sponsors": remaining,
        "show_my_channels": not my_ok or not order_ok,
        "new_unsubscribed": new_unsub,
        "all_unsubscribed": list(dict.fromkeys(pf_unsubscribed + ([OWN_CHANNELS_PENALTY_KEY] if not my_ok else []))),
        "free_unsubscribed": free_unsubscribed,
        "status_map": status_map,
    }


PENALTY_STOP_TEXT = (
    "{krest} Вы отписались от спонсоров\n\n"
    "{serdce2} Бесплатные игры заблокированы\n\n"
    "{cat} Подпишитесь снова, чтобы продолжить!"
)


async def notify_sponsor_penalty(
        bot: Bot,
        user_id: int,
        active_message_id: int | None,
        remaining_sponsors: list,
        show_my_channels: bool,
) -> None:
    text = (
        f"<b>{PENALTY_STOP_TEXT.format(krest=EMOJI['net'], serdce2=EMOJI['serdce2'], cat=EMOJI['cat'])}</b>"
    )
    # Показываем все каналы, от которых отписался (свои + PiarFlow) + новых спонсоров
    keyboard, _, _, _ = await build_penalty_keyboard(bot, user_id)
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
            async with connect_db() as db:
                await db.execute(
                    "UPDATE users SET active_message_id = ? WHERE user_id = ?",
                    (msg.message_id, user_id),
                )
                await db.commit()
        except Exception:
            pass


async def has_active_penalty(user_id: int) -> bool:
    """Возвращает True, если у пользователя активен штраф за отписку (ядро)."""
    return await sponsor_penalty.is_active(get_db_path(), BOT_NAME, user_id)


async def clear_own_channel_penalty(user_id: int) -> None:
    """Снимает штраф по своим каналам, если пользователь снова на них подписан.
    «Вернул» (own_returned) засчитывается здесь, иначе own_unsubscribed > own_returned
    навсегда и sponsor_penalty_loop продолжает обрабатывать пользователя каждые 180с."""
    async with connect_db() as db:
        cur = await db.execute("SELECT unsubscribed_links FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        if not row:
            return
        unsub_list = parse_json_list(row[0]) if row[0] else []
        if OWN_CHANNELS_PENALTY_KEY not in unsub_list:
            return
        remaining_unsub = [l for l in unsub_list if l != OWN_CHANNELS_PENALTY_KEY]
        penalty_notified = 1 if remaining_unsub else 0
        now = int(time.time())
        await db.execute(
            "UPDATE users SET unsubscribed_links=?, sponsor_penalty_notified=?, own_active=?, own_returned=own_returned+1, own_subscribed_at=?, own_24h_completed=0 WHERE user_id=?",
            (json.dumps(remaining_unsub, ensure_ascii=False), penalty_notified, len(CHANNELS), now, user_id)
        )
        await db.execute(
            "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'own', 'returned', ?)",
            (user_id, OWN_CHANNELS_PENALTY_KEY, now)
        )
        # Записываем возврат в own_subscription_history
        for ch in CHANNELS:
            task_id = ch.get("task_id", 0)
            await db.execute(
                "INSERT OR REPLACE INTO own_subscription_history (task_id, user_id, channel_id, action, created_at) VALUES (?, ?, ?, 'resubscribed', ?)",
                (task_id, user_id, ch["chat_id"], now)
            )
        await db.commit()


async def build_penalty_only_keyboard(bot, user_id: int, chat_id: int = 0):
    """Клавиатура штрафа ТОЛЬКО со штрафными спонсорами (без новых).
    Новых спонсоров не запрашиваем и не добавляем."""
    if await own_channels_completed(user_id):
        my_ok = True
    else:
        my_ok, _ = await check_own_channels_subscription(bot, user_id)
    order_ok, _ = await check_order_slots(bot, user_id)
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT unsubscribed_links FROM users WHERE user_id=?",
            (user_id,)
        )
        row = await cur.fetchone()
    unsub_json = row[0] if row else '[]'
    unsub_links = [l for l in parse_json_list(unsub_json) if l != OWN_CHANNELS_PENALTY_KEY]

    keyboard = []
    # Свои каналы + отписанные заказы (по 2 в ряд)
    if not my_ok or not order_ok:
        row = []
        for ch in await own_channel_buttons(bot, user_id):
            row.append(InlineKeyboardButton(
                text=ch["name"], url=ch["url"], icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
            ))
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
    # Отписанные спонсоры (по одному)
    for link in unsub_links:
        keyboard.append([InlineKeyboardButton(
            text="Кликни", url=link, icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
        )])
    keyboard.append([
        InlineKeyboardButton(
            text="Проверить",
            callback_data="piarflow:check", icon_custom_emoji_id="5841383031272641845", style="success"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def penalty_sponsors_keyboard(sponsors, show_my_channels=False):
    keyboard = []
    if show_my_channels:
        row = []
        for channel in CHANNELS:
            row.append(
                InlineKeyboardButton(
                    text=channel["name"],
                    url=channel["url"], icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
                )
            )
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
    row = []
    for sponsor in sponsors:
        # Sponsor is now a Sponsor dataclass, not dict
        link = sponsor.url if hasattr(sponsor, 'url') else sponsor.get('link', '')
        row.append(
            InlineKeyboardButton(
                text="Кликни",
                url=link, icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
            )
        )
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([
        InlineKeyboardButton(
            text="Проверить",
            callback_data="piarflow:check", icon_custom_emoji_id="5841383031272641845", style="success"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


async def build_penalty_keyboard(bot, user_id: int, chat_id: int = 0):
    """Собирает клавиатуру штрафа ТОЛЬКО для PiarFlow спонсоров:
    - отписанные спонсоры PiarFlow,
    - новые спонсоры (если PiarFlow их выдал).
    Own-спонсоры НЕ попадают в штрафы — они работают через обязательную подписку (гейт при старте/спине).
    Возвращает (keyboard, new_links, unsub_pf_links)."""
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT sponsor_links, unsubscribed_links, pending_sponsor_links, "
            "sponsor_statuses, sponsors_completed_links FROM users WHERE user_id=?",
            (user_id,)
        )
        row = await cur.fetchone()
    sl_json, unsub_json, pending_json, statuses_json, completed_json = row if row else ('[]', '[]', '[]', '{}', '[]')
    unsub_links = [l for l in parse_json_list(unsub_json) if l != OWN_CHANNELS_PENALTY_KEY]
    statuses_dict = parse_json_dict(statuses_json)
    # not_counted-линки мертвы — не требуем переподписки
    unsub_links = [l for l in unsub_links if statuses_dict.get(l) != "not_counted"]
    # TGrass: один оффер может лежать несколькими url (разные of_id) — одна кнопка на оффер
    _seen_canon = set()
    unsub_links = [l for l in unsub_links
                   if not (sponsor_penalty.canon_url(l) in _seen_canon
                           or _seen_canon.add(sponsor_penalty.canon_url(l)))]

    # Штраф: только отписанные спонсоры. Новые не добавляем — иначе каждый
    # ребилд клавиатуры дёргал бы get_sponsors_for_user и жёг выдачу спонсоров.
    new_links = []

    keyboard_flat = []
    # Отписанные спонсоры PiarFlow
    for link in unsub_links:
        keyboard_flat.append(InlineKeyboardButton(
            text="Кликни", url=link, icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
        ))
    # По 2 кнопки в ряд
    keyboard = [keyboard_flat[i:i + 2] for i in range(0, len(keyboard_flat), 2)]
    keyboard.append([
        InlineKeyboardButton(
            text="Проверить",
            callback_data="piarflow:check", icon_custom_emoji_id="5841383031272641845", style="success"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=keyboard), new_links, unsub_links, []


async def sponsor_penalty_loop():
    slow_ts = {}
    SLOW_INTERVAL = 900  # 15 мин для юзеров только с not_counted/unsubscribed линками
    while True:
        try:
            now = int(time.time())
            # Зеркалируем активные штрафы ядра (user_penalties) в legacy-флаги users.db —
            # webhook-сервер в users.db больше не пишет.
            await sponsor_penalty.sync_legacy_flags(get_db_path(), BOT_NAME)
            async with connect_db() as db:
                cur = await db.execute("""
                    SELECT user_id, sponsor_links, piarflow_links, active_message_id,
                           unsubscribed_links, sponsor_penalty_notified, sponsors_active, sponsor_statuses,
                           sponsors_unsubscribed, sponsors_returned,
                           own_unsubscribed, own_returned, own_reward_given, own_24h_completed
                    FROM users
                    WHERE sponsor_penalty_notified = 1
                       OR sponsors_active > 0
                       OR sponsors_unsubscribed > sponsors_returned
                       OR own_unsubscribed > own_returned
                       OR (own_reward_given = 1 AND own_24h_completed = 0)
                """)
                users = await cur.fetchall()
            for (user_id, sl_json, pf_json, msg_id, unsub_json, penalty_notified, sp_active,
                 statuses_json, sp_unsub, sp_ret, own_unsub, own_ret, own_rg, own_24h) in users:
                # Медленная полоса: все линки мёртвые (not_counted/unsubscribed) и нет
                # штрафов/own-проблем — проверять раз в SLOW_INTERVAL, не каждые 30с.
                fast = bool(penalty_notified or sp_unsub > sp_ret or own_unsub > own_ret
                            or (own_rg and not own_24h))
                if not fast:
                    st = parse_json_dict(statuses_json)
                    for l in parse_json_list(sl_json):
                        if st.get(l) not in ("not_counted", "unsubscribed"):
                            fast = True
                            break
                if fast:
                    slow_ts.pop(user_id, None)
                elif now - slow_ts.get(user_id, 0) < SLOW_INTERVAL:
                    continue
                else:
                    slow_ts[user_id] = now
                violation = await detect_sponsor_violations(bot, user_id, sl_json, pf_json, unsub_json, statuses_json)
                async with connect_db() as db:
                    # Отписки от not_counted-спонсоров (без штрафа) — подтверждены через API
                    free_unsub_items = violation.get("free_unsubscribed", [])
                    if free_unsub_items:
                        cur = await db.execute("SELECT sponsor_statuses, sponsor_links FROM users WHERE user_id = ?",
                                               (user_id,))
                        frow = await cur.fetchone()
                        f_statuses = parse_json_dict(frow[0]) if frow else {}
                        f_links = parse_json_list(frow[1]) if frow else []
                        f_links = [l for l in f_links if l not in free_unsub_items]
                        for f_link in free_unsub_items:
                            # не удаляем запись: статус "unsubscribed" блокирует повторную
                            # выдачу награды при следующей подписке на тот же линк
                            f_statuses[f_link] = "unsubscribed"
                        await db.execute("""
                            UPDATE users SET
                                sponsors_unsubscribed_free = sponsors_unsubscribed_free + ?,
                                sponsors_active_not_counted = MAX(0, sponsors_active_not_counted - ?),
                                sponsors_active = MAX(0, sponsors_active - ?),
                                sponsor_links = ?, sponsor_statuses = ?
                            WHERE user_id = ?
                        """, (len(free_unsub_items), len(free_unsub_items), len(free_unsub_items),
                              json.dumps(f_links, ensure_ascii=False),
                              json.dumps(f_statuses, ensure_ascii=False), user_id))
                        for f_link in free_unsub_items:
                            await db.execute(
                                "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'unsubscribed_free', ?)",
                                (user_id, f_link, now))
                        await db.commit()
                    if violation["has_violation"]:
                        if violation["is_new_violation"]:
                            # Учитываем и повторные отписки, даже если штраф уже активен
                            own_new_n = sum(1 for x in violation["new_unsubscribed"] if x == OWN_CHANNELS_PENALTY_KEY)
                            pf_new = [x for x in violation["new_unsubscribed"] if x != OWN_CHANNELS_PENALTY_KEY]
                            active_drop = 0
                            if pf_new:
                                current_links = parse_json_list(sl_json)
                                active_drop = len([l for l in pf_new if l in current_links])
                            # При штрафе обновляем статусы отписанных ссылок
                            cur = await db.execute("SELECT sponsor_statuses FROM users WHERE user_id = ?", (user_id,))
                            row = await cur.fetchone()
                            statuses_dict = parse_json_dict(row[0]) if row else {}

                            # Помечаем отписанные ссылки как unsubscribed
                            for item in violation["new_unsubscribed"]:
                                if item != OWN_CHANNELS_PENALTY_KEY:
                                    statuses_dict[item] = "unsubscribed"

                            await db.execute("""
                                UPDATE users SET sponsors_unsubscribed=sponsors_unsubscribed+?,
                                    own_unsubscribed=own_unsubscribed+?,
                                    sponsors_active=MAX(0,sponsors_active-?), unsubscribed_links=?,
                                    sponsor_penalty_notified=1, sponsor_statuses=?,
                                    own_active=MAX(0,own_active-?)
                                WHERE user_id=?
                            """, (len(pf_new), own_new_n, active_drop,
                                  json.dumps(
                                      list(dict.fromkeys(parse_json_list(unsub_json) + violation["new_unsubscribed"])),
                                      ensure_ascii=False),
                                  json.dumps(statuses_dict, ensure_ascii=False),
                                  own_new_n,
                                  user_id))
                            # Штраф по своим каналам — награда за подписку больше не положена
                            if own_new_n > 0:
                                # Записываем отписку в историю
                                for ch in CHANNELS:
                                    task_id = ch.get("task_id", 0)
                                    await db.execute(
                                        "INSERT OR REPLACE INTO own_subscription_history (task_id, user_id, channel_id, action, created_at) VALUES (?, ?, ?, 'unsubscribed', ?)",
                                        (task_id, user_id, ch["chat_id"], now)
                                    )
                                await db.commit()
                            if own_new_n:
                                await db.execute("UPDATE users SET own_reward_given=1 WHERE user_id=?", (user_id,))
                            for item in violation["new_unsubscribed"]:
                                st = "own" if item == OWN_CHANNELS_PENALTY_KEY else "piarflow"
                                await db.execute(
                                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, ?, 'unsubscribed', ?)",
                                    (user_id, item, st, now))
                            await db.commit()
                            await notify_sponsor_penalty(bot, user_id, msg_id, violation["remaining_sponsors"],
                                                         violation["show_my_channels"])
                    else:
                        # Обновляем статусы подписок при каждой проверке
                        cur = await db.execute("SELECT sponsor_statuses FROM users WHERE user_id = ?", (user_id,))
                        row = await cur.fetchone()
                        statuses_dict = parse_json_dict(row[0]) if row else {}

                        # Статусы уже получены в detect_sponsor_violations — обновляем без второго запроса к API.
                        if violation.get("status_map"):
                            free_set = set(free_unsub_items)
                            for link, current_status in violation["status_map"].items():
                                if link in free_set:
                                    continue
                                # Обновляем статус только если он изменился.
                                # Статус "completed" не трогаем — задание выполнено, штраф не применяется
                                old_status = statuses_dict.get(link)
                                if old_status != current_status and old_status != "completed":
                                    statuses_dict[link] = current_status
                            await db.execute("UPDATE users SET sponsor_statuses = ? WHERE user_id = ?",
                                             (json.dumps(statuses_dict, ensure_ascii=False), user_id))

                        # Вернувшиеся после штрафа спонсоры начинают новый период удержания 24ч:
                        # иначе старый subscribed_at дал бы награду сразу за возврат (process_24h_completions
                        # успела бы завершить их ещё до ветки «вернул» ниже).
                        returned_unsub = [
                            l for l in parse_json_list(unsub_json)
                            if l != OWN_CHANNELS_PENALTY_KEY and violation.get("status_map", {}).get(l) == "subscribed"
                        ]
                        if returned_unsub:
                            cur = await db.execute("SELECT sponsor_subscribed_at FROM users WHERE user_id=?",
                                                   (user_id,))
                            srow = await cur.fetchone()
                            subscribed_at = parse_json_dict(srow[0]) if srow else {}
                            for l in returned_unsub:
                                subscribed_at[l] = now
                            await db.execute("UPDATE users SET sponsor_subscribed_at=? WHERE user_id=?",
                                             (json.dumps(subscribed_at, ensure_ascii=False), user_id))

                        await process_24h_completions(db, user_id, now)
                        await db.commit()
                        await process_own_channels_completion(db, bot, user_id, now)
                        await db.commit()
                        try:
                            await sync_order_holds(
                                bot, user_id,
                                await own_subscribed_channel_ids(bot, user_id)
                            )
                        except Exception:
                            pass
                        if penalty_notified:
                            # Пользователь снова подписался - увеличиваем sponsors_returned.
                            # Перечитываем состояние из БД, чтобы не обработать повторно,
                            # если штраф уже снят через «Проверить» (piarflow_check).
                            cur = await db.execute(
                                "SELECT sponsor_penalty_notified, unsubscribed_links FROM users WHERE user_id=?",
                                (user_id,))
                            prow = await cur.fetchone()
                            if prow and prow[0] == 1:
                                unsub_count = parse_json_list(prow[1])
                                if unsub_count:
                                    real_unsub = [l for l in unsub_count if l != OWN_CHANNELS_PENALTY_KEY]
                                    own_returned_n = len(unsub_count) - len(real_unsub)
                                    # При возвращении подписки обновляем статусы
                                    # Возвращаем статусы для вернувшихся подписок
                                    for item in unsub_count:
                                        if item != OWN_CHANNELS_PENALTY_KEY:
                                            statuses_dict[item] = "subscribed"
                                    # Вернувшиеся спонсоры начинают новый период удержания 24ч:
                                    # иначе старый subscribed_at дал бы награду сразу за возврат.
                                    cur = await db.execute("SELECT sponsor_subscribed_at FROM users WHERE user_id=?",
                                                           (user_id,))
                                    srow = await cur.fetchone()
                                    subscribed_at = parse_json_dict(srow[0]) if srow else {}
                                    for item in real_unsub:
                                        subscribed_at[item] = now

                                    await db.execute(
                                        "UPDATE users SET sponsors_returned=sponsors_returned+?, own_returned=own_returned+?, sponsors_active=sponsors_active+?, sponsor_penalty_notified=0, unsubscribed_links='[]', sponsor_statuses=?, sponsor_subscribed_at=? WHERE user_id=?",
                                        (len(real_unsub), own_returned_n, len(real_unsub),
                                         json.dumps(statuses_dict, ensure_ascii=False),
                                         json.dumps(subscribed_at, ensure_ascii=False), user_id))
                                    if own_returned_n > 0:
                                        await db.execute(
                                            "UPDATE users SET own_subscribed_at=?, own_24h_completed=0, own_active=? WHERE user_id=?",
                                            (now, user_id, len(CHANNELS)))
                                    for item in unsub_count:
                                        st = "own" if item == OWN_CHANNELS_PENALTY_KEY else "piarflow"
                                        await db.execute(
                                            "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, ?, 'returned', ?)",
                                            (user_id, item, st, now))
                                    await db.commit()
                                else:
                                    # Штраф мог быть наложен только по заказам own (список отписок
                                    # пуст) — подписки возвращены, снимаем уведомление штрафа.
                                    await db.execute(
                                        "UPDATE users SET sponsor_penalty_notified=0 WHERE user_id=?",
                                        (user_id,)
                                    )
                                    await db.commit()
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(SPONSOR_PENALTY_CHECK_INTERVAL)


async def create_start_keyboard(user_id: int, nft: bool = False) -> InlineKeyboardMarkup:
    async with connect_db() as db:
        cur = await db.execute("""
            SELECT promo_free_throws
            FROM users
            WHERE user_id = ?
        """, (user_id,))

        row = await cur.fetchone()

    promo_free_throws = row[0] if row else 0

    buttons = []

    if not nft:
        free_text = (
            f"Крутить • бесплатно [{promo_free_throws}]"
            if promo_free_throws > 0
            else "Крутить • бесплатно"
        )

        buttons.append([
            InlineKeyboardButton(
                text=free_text,
                callback_data="play:free",
                icon_custom_emoji_id="5246790030852116290",
                style="success"
            )
        ])

    if nft:
        buttons.append([
            InlineKeyboardButton(
                text="Крутить • 5 ⭐️",
                callback_data="play:nft",
                icon_custom_emoji_id="5197423762651226991"
            ),
            InlineKeyboardButton(
                text="Крутить • 10 ⭐️",
                callback_data="play:nftpremium",
                icon_custom_emoji_id="5395765764697369708"
            )
        ])
    else:
        buttons.append([
            InlineKeyboardButton(
                text="Крутить • 1 ⭐️",
                callback_data="play:default",
                icon_custom_emoji_id="5197423762651226991"
            ),
            InlineKeyboardButton(
                text="Крутить • 2 ⭐️",
                callback_data="play:premium",
                icon_custom_emoji_id="5395765764697369708"
            )
        ])
    buttons.extend([
        # 1 ряд (одна кнопка)
        [
            InlineKeyboardButton(
                text="Кошелек",
                callback_data="wallet",
                icon_custom_emoji_id="5258204546391351475"
            )
        ],

        # 2 ряд (две кнопки)
        [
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
        ],

        # 3 ряд (две кнопки)
        [
            InlineKeyboardButton(
                text="Рефералы",
                callback_data="invite",
                icon_custom_emoji_id="5467450727372693938"
            ),
            InlineKeyboardButton(
                text="Топ игроков",
                callback_data="top",
                icon_custom_emoji_id="5280769763398671636"
            )
        ],

        # 4 ряд (объединённые кнопки, как вы просили)
        [
            InlineKeyboardButton(
                text="Помощь",
                callback_data="help",
                icon_custom_emoji_id="5409181322679706928"
            ),
            InlineKeyboardButton(
                text="Обычный режим" if nft else "NFT режим",
                callback_data="toggle_nft:0" if nft else "toggle_nft:1",
                icon_custom_emoji_id=("5280598054901145762" if nft else "5384369927970910321")
            )
        ]
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# Хранилище NFT-режима по user_id (чтобы не сбрасывался при навигации)
user_nft_mode: dict[int, bool] = {}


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

    user_nft_mode[query.from_user.id] = nft_on

    new_kb = await create_start_keyboard(user_id=query.from_user.id, nft=nft_on)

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
            InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def create_back_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def create_okay_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="Ясненько", callback_data="back", icon_custom_emoji_id="5233638274056083197")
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
    async with connect_db() as db:
        async with db.execute('SELECT balance FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return row[0]
            return 0


async def get_user_prefs(user_id: int):
    async with connect_db() as db:
        async with db.execute('SELECT balance, free_throws, language, feed_type, ref_notify FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return {"balance": row[0] or 0, "free_throws": row[1] or 0, "language": row[2] or 'ru', "feed_type": row[3] or 'girl', "ref_notify": row[4] if row[4] is not None else 1}
            return {"balance": 0, "free_throws": 0, "language": 'ru', "feed_type": 'girl', "ref_notify": 1}


def get_feed_label(feed_type: str, lang: str) -> tuple[str, str]:
    labels = {'girl': 'Девочки', 'boy': 'Мальчики', 'any': 'Все'}
    if feed_type == 'girl':
        return '<tg-emoji emoji-id="5834515786588229330">👧</tg-emoji>', labels['girl']
    elif feed_type == 'boy':
        return '<tg-emoji emoji-id="5390950002551954897">👦</tg-emoji>', labels['boy']
    elif feed_type == 'any':
        return '<tg-emoji emoji-id="6032609071373226027">👫</tg-emoji>', labels['any']
    return '<tg-emoji emoji-id="5834515786588229330">👧</tg-emoji>', labels['girl']


@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    username = message.from_user.username
    name = message.from_user.first_name
    referrer_id = None

    await state.clear()

    # Удаляем сообщение пользователя (/start)
    try:
        await message.delete()
    except:
        pass

    if " " in message.text:
        _, referrer_code = message.text.split(" ", 1)
        if referrer_code.isdigit():
            referrer_id = int(referrer_code)

    async with connect_db() as db:
        cur = await db.execute(
            """
            SELECT
                welcome_sent,
                active_message_id
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )

        row = await cur.fetchone()

        if not row:

            await db.execute(
                """
                INSERT INTO users
                (
                    user_id,
                    username,
                    referrer_id,
                    welcome_sent
                )
                VALUES (?, ?, ?, 0)
                """,
                (
                    user_id,
                    username,
                    referrer_id
                )
            )

            await db.commit()

            if referrer_id:
                await db.execute("UPDATE users SET referals = referals + 1 WHERE user_id = ?", (referrer_id,))
                await db.commit()

            welcome_sent = 0
            active_message_id = None

        else:

            welcome_sent = row[0]
            active_message_id = row[1]

        # Удаляем предыдущее активное сообщение
        if active_message_id:
            try:
                await bot.delete_message(
                    user_id,
                    active_message_id
                )
            except:
                pass

        balance = await get_user_balance(user_id)

    if message.text == "/start details":

        # 1. Получаем сохраненный ID активного сообщения из БД
        async with connect_db() as db:
            cur = await db.execute(
                "SELECT active_message_id FROM users WHERE user_id = ?",
                (user_id,)
            )
            row = await cur.fetchone()

            message_id = row[0] if row else None

        text = (
            f"<b>{EMOJI['stars']} Получай подарок за каждую победу\n\n"
            f"{EMOJI['serdce2']} Бесплатный прокрут\n"
            f"{EMOJI['podarok']} Подарок за 15 {EMOJI['stars']} — {EMOJI['mishka']}{EMOJI['serdce']}\n\n"
            f"{EMOJI['money1']} Обычный прокрут\n"
            f"{EMOJI['podarok']} Подарок за 25-50 {EMOJI['stars']} — {EMOJI['mishka']}{EMOJI['serdce']}{EMOJI['raketa']}{EMOJI['podarok']}"
            f"{EMOJI['roza']}{EMOJI['tortik']}{EMOJI['buket']}{EMOJI['bokal']}\n\n"
            f"{EMOJI['money2']} Премиум-прокрут\n"
            f"{EMOJI['podarok']} Подарок за 50-100 {EMOJI['stars']} — "
            f"{EMOJI['raketa']}{EMOJI['tortik']}{EMOJI['bokal']}"
            f"{EMOJI['buket']}{EMOJI['kolco']}{EMOJI['almaz']}"
            f"<blockquote>+ возможность выиграть NFT (Шанс 2%)</blockquote>\n\n"
            f"{EMOJI['pepe']} NFT режим\n\n"
            f"{EMOJI['money1']} Обычный прокрут\n"
            f"{EMOJI['podarok1']} NFT Подарок за ≈500 {EMOJI['stars']}\n\n"
            f"{EMOJI['money2']} Премиум-прокрут\n"
            f"{EMOJI['podarok1']} NFT Подарок за ≈1000 {EMOJI['stars']}\n\n"
            f"{EMOJI['strelka']} <a href='{Channel_Live}'>Live Выигрыши</a> {EMOJI['tochka']}</b>"
        )

        # 2. Пробуем отредактировать старое сообщение
        if message_id:
            try:
                await bot.edit_message_text(
                    chat_id=user_id,
                    message_id=message_id,
                    text=text,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                    reply_markup=create_okay_keyboard()
                )

                # Сохраняем этот же ID обратно (на случай, если клавиатура изменилась)
                async with connect_db() as db:
                    await db.execute("UPDATE users SET active_message_id = ? WHERE user_id = ?", (message_id, user_id))
                    await db.commit()

                return  # Выход из функции, так как сообщение успешно обновлено

            except Exception:
                # Если редактура упала (сообщение удалено или битый ID), просто идем дальше к send_message
                pass

        # 3. Если старого сообщения нет или оно сломано — шлем новое
        msg = await bot.send_message(
            user_id,
            text,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=create_okay_keyboard()
        )

        # 4. Сохраняем ID нового сообщения в базу
        async with connect_db() as db:
            await db.execute("UPDATE users SET active_message_id = ? WHERE user_id = ?", (msg.message_id, user_id))
            await db.commit()

        async with connect_db() as db:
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

        return

    if not welcome_sent:
        await bot.send_message(
            user_id,
            f"<b>{EMOJI['privet']} Привет, {name or username}!\n\n"
            f"{EMOJI['podarok1']} В этом боте ты можешь бесплатно играть "
            f"и выигрывать звезды. Победа дает 15 звезд\n\n"
            f"{EMOJI['referals']} Приглашай друзей и получай +1 попытку за каждого!\n\n"
            f"{EMOJI['samolet']} Все выводы осуществляются через fragment.com, "
            f"зарабатывай звезды и выводи их прямо на свой аккаунт!</b>",
            parse_mode="HTML"
        )

        async with connect_db() as db:
            await db.execute(
                """
                UPDATE users
                SET welcome_sent = 1
                WHERE user_id = ?
                """,
                (user_id,)
            )
            await db.commit()

    caption = (
        f"<b>{EMOJI['pepe']}Подарки за сердца\n\n"
        f"{EMOJI['serdce']} Собери 5 одинаковых сердец и получи крутой подарок!\n"
        f"<a href='https://t.me/{BOT_USERNAME}?start=details'>"
        f"<blockquote>Подробнее</blockquote></a>\n\n"
        f"{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n"
        f"{EMOJI['lineleft']}{''.join(TWIST_HEARTS[color] for color in rolled_colors)}{EMOJI['lineright']}\n"
        f"{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n"
        f"{EMOJI['strelka']} <a href='{Channel_Live}'>Live Выигрыши</a> {EMOJI['tochka']}\n\n"
        f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
    )

    msg = await bot.send_message(
        user_id,
        caption,
        parse_mode="HTML",
        reply_markup=await create_start_keyboard(user_id, nft=user_nft_mode.get(user_id, False)),
        disable_web_page_preview=True
    )

    async with connect_db() as db:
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
                    callback_data="claim_profile_bonus", icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1], style="success"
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


HEARTS_STREAK_REWARDS = {
    1: 1,
    2: 2,
    3: 3,
    4: 4,
    5: 5,
    6: 7,
}

HEARTS_STREAK_EMOJIS = {
    1: EMOJI["fire1"],
    2: EMOJI["fire2"],
    3: EMOJI["fire3"],
    4: EMOJI["fire4"],
    5: EMOJI["fire5"],
    6: EMOJI["fire6"],
    7: EMOJI["fire7"],
}

HEARTS_STREAK_REWARDS_TEXT = (
    f"{EMOJI['podarok']} Награды за серию:\n"
    f"{EMOJI['fire1']} День 1: +1 попытка\n"
    f"{EMOJI['fire2']} День 2: +2 попыток\n"
    f"{EMOJI['fire3']} День 3: +3 попыток\n"
    f"{EMOJI['fire4']} День 4: +4 попыток\n"
    f"{EMOJI['fire5']} День 5: +5 попыток\n"
    f"{EMOJI['fire6']} День 6: +7 попыток\n"
    f"{EMOJI['fire7']} День 7+: +10 попыток"
)


def moscow_date() -> str:
    return datetime.now(ZoneInfo("Europe/Moscow")).strftime("%Y-%m-%d")


def get_hearts_streak_reward(streak: int) -> int:
    if streak >= 7:
        return 10
    return HEARTS_STREAK_REWARDS.get(streak, 1)


async def update_activity_streak_hearts(db, user_id: int) -> tuple[int, str]:
    today = moscow_date()
    cur = await db.execute(
        "SELECT activity_streak, activity_streak_date, activity_bonus_claimed FROM users WHERE user_id=?",
        (user_id,)
    )
    row = await cur.fetchone()
    if not row:
        return 1, today
    streak, last_date, claimed = row
    last_date = last_date or ""
    if last_date == today:
        return (streak or 1), today
    if last_date:
        try:
            last_dt = datetime.strptime(last_date, "%Y-%m-%d").replace(tzinfo=ZoneInfo("Europe/Moscow"))
            today_dt = datetime.strptime(today, "%Y-%m-%d").replace(tzinfo=ZoneInfo("Europe/Moscow"))
            diff = (today_dt - last_dt).days
        except:
            diff = 999
        if diff == 1 and claimed:
            new_streak = (streak or 0) + 1
        else:
            new_streak = 1
    else:
        new_streak = 1
    await db.execute(
        "UPDATE users SET activity_streak=?, activity_streak_date=?, activity_bonus_claimed=0 WHERE user_id=?",
        (new_streak, today, user_id)
    )
    await db.commit()
    return new_streak, today


async def check_activity_bonus_hearts(db, user_id: int, bio_ok: bool = False) -> dict:
    today = moscow_date()
    # Считаем игры за сегодня из free_throws
    cur = await db.execute("""
        SELECT COUNT(*) FROM free_throws
        WHERE user_id = ? AND DATE(used_at) = ?
    """, (user_id, today))
    games_today = (await cur.fetchone())[0] or 0

    # Считаем рефералов за сегодня (с 00:00 МСК), только те, кто сыграл минимум 3 раз.
    # registration_date хранится в UTC — сравниваем с началом суток по МСК
    day_start = int(datetime.now(MOSCOW_TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    cur = await db.execute("""
        SELECT COUNT(*) FROM users
        WHERE referrer_id = ? AND datetime(registration_date) >= datetime(?, 'unixepoch') AND opening >= 3
    """, (user_id, day_start))
    refs_today = (await cur.fetchone())[0] or 0

    cur = await db.execute("""
        SELECT activity_bonus_claimed
        FROM users WHERE user_id = ?
    """, (user_id,))
    row = await cur.fetchone()
    if not row:
        return {"games": 0, "refs": 0, "bio": False, "claimed": False,
                "games_pct": 0, "refs_pct": 0, "bio_pct": 0, "total_pct": 0, "all_done": False}
    claimed = row[0]
    games_count = min(games_today or 0, 5)
    refs_count = min(refs_today or 0, 3)
    games_pct = (games_count / 5) * 100
    refs_pct = (refs_count / 3) * 100
    bio_pct = 100.0 if bio_ok else 0.0
    total_pct = games_pct * 0.4 + refs_pct * 0.4 + bio_pct * 0.2
    return {
        "games": games_count, "refs": refs_count, "bio": bio_ok,
        "claimed": bool(claimed), "games_pct": games_pct, "refs_pct": refs_pct,
        "bio_pct": bio_pct, "total_pct": total_pct, "all_done": total_pct >= 100,
    }


async def _ensure_activity_bonus_schema_hearts(db):
    cur = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='bio_penalty'")
    if (await cur.fetchone()) is None:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bio_penalty (
                user_id INTEGER PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'none',
                warning_ts INTEGER DEFAULT 0,
                deadline INTEGER DEFAULT 0,
                message_id INTEGER DEFAULT 0,
                penalty_ts INTEGER DEFAULT 0
            )
        """)
    cur = await db.execute("PRAGMA table_info(users)")
    cols = {row[1] for row in await cur.fetchall()}
    for col_name, col_def in {
        "activity_bonus_claimed": "INTEGER DEFAULT 0",
        "activity_bonus_max_claimed": "INTEGER DEFAULT 0",
        "promo_free_throws": "INTEGER DEFAULT 0",
    }.items():
        if col_name not in cols:
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")
            except Exception:
                pass


@dp.callback_query(F.data == "bonus")
async def activity_bonus_handler_hearts(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    bio_ok = await has_profile_bonus(bot, user_id)

    # Если есть активный штраф — показываем только штрафных спонсоров
    if await has_active_penalty(user_id):
        kb = await build_penalty_only_keyboard(bot, user_id, callback.message.chat.id)
        await callback.message.edit_text(
            f"<b>{EMOJI['net']} У вас есть активный штраф за отписку от спонсоров "
            f"менее чем через 24 часа\n\n"
            f"{EMOJI['invited']} Подпишитесь снова, чтобы иметь возможность "
            f"получать бонус</b>",
            parse_mode="HTML",
            reply_markup=kb
        )
        await callback.answer()
        return

    async with connect_db() as db:
        streak, today = await update_activity_streak_hearts(db, user_id)
        progress = await check_activity_bonus_hearts(db, user_id, bio_ok)

    streak_emoji = HEARTS_STREAK_EMOJIS.get(min(streak, 7), EMOJI["fire7"])
    bar = create_progress_bar(int(progress["total_pct"]), 0, 100, 100, 10)

    games_status = (
        f"{EMOJI['da'] if progress['games'] >= 5 else EMOJI['net']} "
        f"{progress['games']}/5 игр ({progress['games_pct']:.0f}%)"
    )
    refs_status = (
        f"{EMOJI['da'] if progress['refs'] >= 3 else EMOJI['net']} "
        f"{progress['refs']}/3 реф. ({progress['refs_pct']:.0f}%)"
    )
    bio_status = (
        f"{EMOJI['da'] if bio_ok else EMOJI['net']} "
        f"{'Выполнено' if bio_ok else 'Не выполнено'} ({progress['bio_pct']:.0f}%)"
    )

    reward_throws = get_hearts_streak_reward(streak)

    if progress["all_done"] and not progress["claimed"]:
        status_line = f"{EMOJI['da']} Все условия выполнены!"
        reward_line = f"{EMOJI['podarok1']} Бонус: +{reward_throws} попыток ({streak_emoji} день {streak})"
    elif progress["claimed"]:
        status_line = f"{EMOJI['da']} Бонус получен!"
        reward_line = f"{EMOJI['podarok1']} Получено +{reward_throws} попыток ({streak_emoji} день {streak})"
    else:
        status_line = f"{EMOJI['info']} Прогресс — {progress['total_pct']:.0f}%"
        reward_line = f"{EMOJI['podarok1']} Бонус: +{reward_throws} попыток ({streak_emoji} день {streak})"

    await callback.message.edit_text(
        f"<b>{EMOJI['bonus']} Бонус за активность\n\n"
        f"<blockquote>Серия выполнения — {streak_emoji} день {streak}\n"
        f"{bar} {EMOJI['podarok1']}\n"
        f"{status_line}</blockquote>\n\n"
        f"{EMOJI['game']} Сыграть 5 игр\n{games_status}\n\n"
        f"{EMOJI['referals']} Пригласить 3 рефералов\n{refs_status}\n\n"
        f"{EMOJI['eye']} Иметь приписку в био\n{bio_status}\n\n"
        f"<blockquote expandable>{HEARTS_STREAK_REWARDS_TEXT}</blockquote>\n\n"
        f"<blockquote>{reward_line}\n"
        f"{EMOJI['info']} Приписка: <code>{BONUS_TEXT}</code></blockquote></b>",
        parse_mode="HTML",
        reply_markup=hearts_activity_bonus_keyboard(claimed=progress["claimed"])
    )
    await callback.answer()


def hearts_activity_bonus_keyboard(claimed=False):
    buttons = []
    if not claimed:
        buttons.append([InlineKeyboardButton(
            text="Получить бонус",
            callback_data="claim_activity_bonus_hearts", icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1], style="success"
        )])
    buttons.append([InlineKeyboardButton(
        text="Назад",
        callback_data="back", icon_custom_emoji_id="5258236805890710909"
    )])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@dp.callback_query(F.data == "claim_activity_bonus_hearts")
async def claim_activity_bonus_hearts(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    bio_ok = await has_profile_bonus(bot, user_id)
    async with connect_db() as db:
        streak, today = await update_activity_streak_hearts(db, user_id)
        progress = await check_activity_bonus_hearts(db, user_id, bio_ok)
    streak_emoji = HEARTS_STREAK_EMOJIS.get(min(streak, 7), EMOJI["fire7"])
    if not progress["all_done"]:
        await callback.answer("Выполните все условия!", show_alert=True)
        return
    if progress["claimed"]:
        await callback.answer("Бонус уже получен!", show_alert=True)
        return
    reward = get_hearts_streak_reward(streak)
    try:
        async with connect_db() as db:
            await _ensure_activity_bonus_schema_hearts(db)
            await db.execute(
                "UPDATE users SET activity_bonus_claimed=1, activity_bonus_max_claimed = MAX(COALESCE(activity_bonus_max_claimed,0), ?), promo_free_throws=promo_free_throws+? WHERE user_id=?",
                (streak, reward, user_id)
            )
            # Получил бонус — ставим под контроль приписку в био
            await db.execute(
                "INSERT OR REPLACE INTO bio_penalty (user_id, status, warning_ts, deadline, message_id) VALUES (?, 'none', 0, 0, 0)",
                (user_id,)
            )
            await db.commit()
    except Exception as e:
        print("CLAIM ACTIVITY BONUS ERROR:", e)
        traceback.print_exc()
        await callback.answer("Ошибка начисления бонуса. Попробуйте позже", show_alert=True)
        return
    await callback.answer(f"+{reward} бесплатных попыток!", show_alert=True)
    async with connect_db() as db:
        progress = await check_activity_bonus_hearts(db, user_id, True)
    bar = create_progress_bar(int(progress["total_pct"]), 0, 100, 100, 10)
    await callback.message.edit_text(
        f"<b>{EMOJI['bonus']} Бонус за активность\n\n"
        f"<blockquote>Серия выполнения — {streak_emoji} день {streak}\n"
        f"{bar}\n"
        f"{EMOJI['da']} Бонус получен!</blockquote>\n\n"
        f"{EMOJI['game']} Сыграть 5 игр\n{EMOJI['da']} 5/5 игр (100%)\n\n"
        f"{EMOJI['referals']} Пригласить 3 рефералов\n{EMOJI['da']} {progress['refs']}/3 реф. (100%)\n\n"
        f"{EMOJI['eye']} Иметь приписку в био\n{EMOJI['da']} Активен (100%)\n\n"
        f"<blockquote expandable>{HEARTS_STREAK_REWARDS_TEXT}</blockquote>\n\n"
        f"<blockquote>{EMOJI['podarok1']} Начислено +{reward} попыток! ({streak_emoji} день {streak})</blockquote>\n\n"
        f"{EMOJI['time']} <code>Возвращайтесь завтра!</code></b>",
        parse_mode="HTML",
        reply_markup=hearts_activity_bonus_keyboard(claimed=True)
    )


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

    async with connect_db() as db:

        cur = await db.execute("""
            SELECT
                profile_bonus_enabled,
                profile_bonus_was_removed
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

        profile_bonus_enabled, profile_bonus_was_removed = row

        if profile_bonus_enabled:
            await callback.answer(
                "✅ Бонус уже активен!",
                show_alert=True
            )
            return

        await db.execute("""
            UPDATE users
            SET
                profile_bonus_enabled = 1,
                profile_bonus_active = 1,
                profile_bonus_received = 1,
                last_profile_bonus = ?,
                profile_bonus_returned = CASE
                    WHEN profile_bonus_was_removed = 1 THEN 1
                    ELSE profile_bonus_returned
                END,
                profile_bonus_was_removed = 0
            WHERE user_id = ?
        """, (
            now,
            user_id
        ))

        await db.commit()

    await callback.answer(
        "🎉 Бонус активирован!\n\nТеперь ожидание между попытками всего 1 минута!",
        show_alert=True
    )


async def remove_profile_bonus(user_id):
    async with connect_db() as db:

        await db.execute("""
            UPDATE users
            SET
                profile_bonus_enabled = 0,
                profile_bonus_was_removed = 1
            WHERE user_id = ?
        """, (user_id,))

        await db.commit()

    try:
        await bot.send_message(
            user_id,
            f"""<b>{EMOJI['net']} Вы убрали приписку

<blockquote>— Бонус отключен
— Ожидание между бесплатными попытками снова 5 минут</blockquote></b>
""",
            parse_mode="HTML",
            reply_markup=create_close_keyboard()
        )
    except Exception as e:
        print(e)


async def profile_bonus_checker():
    while True:

        try:

            async with connect_db() as db:

                cur = await db.execute(
                    """
                    SELECT user_id
                    FROM users
                    WHERE profile_bonus_enabled = 1
                    """
                )

                users = await cur.fetchall()

            for (user_id,) in users:

                try:

                    try:
                        chat = await bot.get_chat(user_id)
                    except Exception:
                        # Ошибка запроса (сеть/прокси/блокировка) — НЕ снимаем бонус
                        continue

                    if BONUS_TEXT.lower() not in (chat.bio or "").lower():
                        await remove_profile_bonus(user_id)

                except Exception as e:

                    print(
                        "PROFILE BONUS USER ERROR:",
                        user_id,
                        e
                    )

        except Exception as e:

            print(
                "PROFILE BONUS CHECKER ERROR:",
                e
            )

        await asyncio.sleep(60)


BIO_PENALTY_GRACE_SECONDS = 15 * 60


def bio_penalty_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Проверить приписку",
                    callback_data="check_bio_penalty",
                    icon_custom_emoji_id="5253959125838090076"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Поеб@ть",
                    callback_data="fuck_bio_penalty",
                    icon_custom_emoji_id="5404851570443558493"
                )
            ]
        ]
    )


BIO_PENALTY_WARNING_TEXT = (
    f"<b>{EMOJI['net']} Вы убрали приписку из био!\n\n"
    f"{EMOJI['eye']} Приписка:\n<code>{BONUS_TEXT}</code>\n\n"
    f"{EMOJI['time']} У вас есть 15 минут, чтобы вернуть приписку и не получить штраф</b>"
)


async def reset_activity_streak_penalty(user_id: int) -> None:
    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET activity_streak=0 WHERE user_id=?",
            (user_id,)
        )
        await db.execute(
            "UPDATE bio_penalty SET status='penalty', warning_ts=0, deadline=0, message_id=0, penalty_ts=? WHERE user_id=?",
            (int(time.time()), user_id)
        )
        await db.commit()


async def apply_bio_penalty(user_id: int, message_id: int) -> None:
    await reset_activity_streak_penalty(user_id)
    try:
        await bot.edit_message_text(
            f"<b>{EMOJI['net']} Вы не восстановили приписку!\n\nСерия бонусов сброшена</b>",
            chat_id=user_id,
            message_id=message_id,
            parse_mode="HTML",
            reply_markup=create_close_keyboard()
        )
    except Exception:
        pass


async def reset_all_activity_streaks():
    """Обновляет серии всех юзеров на новый день (00:00 МСК): продлевает тем,
    кто вчера получил бонус, сбрасывает остальным, обнуляет activity_bonus_claimed."""
    today = moscow_date()
    yesterday = (datetime.now(ZoneInfo("Europe/Moscow")) - timedelta(days=1)).strftime("%Y-%m-%d")
    async with connect_db() as db:
        # Продлеваем серию тем, кто вчера получил бонус
        await db.execute(
            "UPDATE users SET activity_streak = activity_streak + 1 "
            "WHERE activity_streak_date = ? AND activity_bonus_claimed = 1",
            (yesterday,)
        )
        # Остальным серия начинается с 1
        await db.execute(
            "UPDATE users SET activity_streak = 1 "
            "WHERE activity_streak_date <> ? "
            "AND NOT (activity_streak_date = ? AND activity_bonus_claimed = 1)",
            (today, yesterday)
        )
        # Новый день: сбрасываем флаг получения и обновляем дату
        await db.execute(
            "UPDATE users SET activity_streak_date = ?, activity_bonus_claimed = 0 "
            "WHERE activity_streak_date <> ?",
            (today, today)
        )
        await db.commit()


async def daily_activity_streak_reset():
    while True:
        now_msk = datetime.now(ZoneInfo("Europe/Moscow"))
        next_midnight = now_msk.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        await asyncio.sleep(max(1.0, (next_midnight - now_msk).total_seconds()))
        try:
            await reset_all_activity_streaks()
        except Exception as e:
            print("DAILY STREAK RESET ERROR:", e)


async def bio_penalty_checker():
    while True:
        try:
            async with connect_db() as db:
                cur = await db.execute(
                    "SELECT user_id, status, deadline, message_id, warning_ts FROM bio_penalty "
                    "WHERE status IN ('none', 'warning')"
                )
                rows = await cur.fetchall()
            now = int(time.time())
            for user_id, status, deadline, message_id, warning_ts in rows:
                try:
                    try:
                        chat = await bot.get_chat(user_id)
                    except Exception:
                        # Ошибка запроса (сеть/прокси/блокировка) — НЕ считаем приписку снятой
                        continue
                    bio_ok = BONUS_TEXT.lower() in (chat.bio or "").lower()
                    if bio_ok:
                        if status == "warning":
                            try:
                                await bot.delete_message(user_id, message_id)
                            except Exception:
                                pass
                            async with connect_db() as db:
                                await db.execute(
                                    "UPDATE bio_penalty SET status='none', warning_ts=0, deadline=0, message_id=0 WHERE user_id=?",
                                    (user_id,)
                                )
                                await db.commit()
                        continue
                    # Приписка не найдена (запрос прошёл успешно — реально сняли)
                    if status == "none":
                        # Отправляем предупреждение (15 минут на возврат)
                        try:
                            msg = await bot.send_message(
                                user_id,
                                BIO_PENALTY_WARNING_TEXT,
                                parse_mode="HTML",
                                reply_markup=bio_penalty_keyboard()
                            )
                            async with connect_db() as db:
                                await db.execute(
                                    "UPDATE bio_penalty SET status='warning', warning_ts=?, deadline=?, message_id=? WHERE user_id=?",
                                    (now, now + BIO_PENALTY_GRACE_SECONDS, msg.message_id, user_id)
                                )
                                await db.commit()
                        except Exception:
                            pass
                    elif status == "warning" and now >= deadline:
                        await apply_bio_penalty(user_id, message_id)
                except Exception as e:
                    print("BIO PENALTY USER ERROR:", user_id, e)
        except Exception as e:
            print("BIO PENALTY CHECKER ERROR:", e)
        await asyncio.sleep(60)


@dp.callback_query(F.data == "check_bio_penalty")
async def check_bio_penalty_callback(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    try:
        chat = await bot.get_chat(user_id)
    except Exception:
        await callback.answer("Ошибка проверки, попробуйте позже", show_alert=True)
        return
    if BONUS_TEXT.lower() in (chat.bio or "").lower():
        async with connect_db() as db:
            await db.execute(
                "UPDATE bio_penalty SET status='none', warning_ts=0, deadline=0, message_id=0 WHERE user_id=?",
                (user_id,)
            )
            await db.commit()
        try:
            await callback.message.delete()
        except Exception:
            pass
        await callback.answer("Приписка восстановлена", show_alert=True)
        return
    # Приписка не найдена - не удаляем сообщение, показываем alert
    await callback.answer("Приписка не найдена", show_alert=True)


@dp.callback_query(F.data == "fuck_bio_penalty")
async def fuck_bio_penalty_callback(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    await reset_activity_streak_penalty(user_id)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer("Серия бонусов сброшена", show_alert=True)


@dp.callback_query(F.data == "wallet")
async def wallet_callback(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    balance = await get_user_balance(user_id)
    await callback.message.edit_text(
        f"<b>{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>",
        parse_mode="HTML",
        reply_markup=create_wallet_keyboard()
    )


async def check_channels_background(
        user_id,
        chat_id,
        message_id,
        bot,
        callback
):
    try:
        subscribed = await is_subscribed(bot, user_id)
    except RuntimeError as e:
        # Обрабатываем ошибку 429 (Rate limit)
        if "429" in str(e):
            try:
                await bot.delete_message(
                    chat_id=chat_id,
                    message_id=message_id
                )
            except Exception:
                pass
            # Получаем active_message_id и редактируем главное сообщение
            async with connect_db() as db:
                cur = await db.execute("SELECT active_message_id FROM users WHERE user_id = ?", (user_id,))
                row = await cur.fetchone()
                active_msg_id = row[0] if row else None
            if active_msg_id:
                try:
                    nft_mode = user_nft_mode.get(user_id, False)
                    keyboard = await create_start_keyboard(user_id, nft=nft_mode)
                    balance = await get_user_balance(user_id)
                    async with connect_db() as db:
                        cur = await db.execute("SELECT rolled_colors FROM users WHERE user_id = ?", (user_id,))
                        row = await cur.fetchone()
                        rolled_colors = parse_json_list(row[0]) if row else []
                    if not rolled_colors:
                        rolled_colors = ['heart'] * 5
                    caption = (
                        f"<b>{EMOJI['pepe']}Подарки за сердца\n\n"
                        f"{EMOJI['serdce']} Собери 5 одинаковых сердец и получи крутой подарок!\n"
                        f"<a href='https://t.me/{BOT_USERNAME}?start=details'>"
                        f"<blockquote>Подробнее</blockquote></a>\n\n"
                        f"{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n"
                        f"{EMOJI['lineleft']}{''.join(TWIST_HEARTS[color] for color in rolled_colors)}{EMOJI['lineright']}\n"
                        f"{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n"
                        f"{EMOJI['strelka']} <a href='{Channel_Live}'>Live Выигрыши</a> {EMOJI['tochka']}\n\n"
                        f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
                    )
                    await bot.edit_message_text(
                        caption,
                        chat_id=chat_id,
                        message_id=active_msg_id,
                        parse_mode="HTML",
                        reply_markup=keyboard,
                        disable_web_page_preview=True
                    )
                except Exception:
                    pass
        return
    except Exception:
        try:
            await bot.delete_message(
                chat_id=chat_id,
                message_id=message_id
            )
        except Exception:
            pass
        return

    if not subscribed:
        penalty_active = await has_active_penalty(user_id)
        try:
            if penalty_active:
                # Штраф активен и пользователь ещё не подписался — оставляем штрафное сообщение
                text = f"<b>{PENALTY_STOP_TEXT.format(krest=EMOJI['net'], serdce2=EMOJI['serdce2'], cat=EMOJI['cat'])}</b>"
                kb, _, _ = await build_penalty_keyboard(bot, user_id)
                await bot.edit_message_text(
                    text,
                    chat_id=chat_id,
                    message_id=message_id,
                    parse_mode="HTML",
                    reply_markup=kb
                )
            else:
                await bot.edit_message_text(
                    f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы получить бесплатные попытки!\n\n"
                    f"{EMOJI['serdce1']} +1 попытка за спонсора "
                    f"(<code>{len(CHANNELS)} × 1 = {len(CHANNELS)}</code> попыток)\n\n"
                    f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
                    chat_id=chat_id,
                    message_id=message_id,
                    parse_mode="HTML",
                    reply_markup=await sub_check_kb(bot, user_id)
                )
        except Exception:
            pass

        return

    # Пользователь подписан — удаляем сообщение "Проверяю подписки..."
    try:
        await bot.delete_message(
            chat_id=chat_id,
            message_id=message_id
        )
    except Exception:
        pass

    # Свои каналы снова подписаны — снимаем свою часть штрафа
    await clear_own_channel_penalty(user_id)

    await show_start_menu(user_id)


@dp.callback_query(F.data == "check_sub")
async def check_sub_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    if not _acquire_check(user_id):
        try:
            await callback.answer("Проверка уже идёт, подождите...", show_alert=False)
        except Exception:
            pass
        return
    try:
        # Показываем лоадер
        loading_msg = await callback.message.edit_text(
            f"<b><i>{EMOJI['loading']} Проверяю подписки...</i></b>",
            parse_mode="HTML"
        )

        # Запускаем проверку
        await check_channels_background(
            user_id=user_id,
            chat_id=callback.message.chat.id,
            message_id=loading_msg.message_id,  # Передаем ID именно нового сообщения-лоадера
            bot=callback.bot,
            callback=callback
        )
    finally:
        _release_check(user_id)


async def increment_opening(user_id):
    async with connect_db() as db:
        await db.execute('UPDATE users SET opening = opening + 1 WHERE user_id = ?', (user_id,))
        await db.commit()

    # Трекинг игр для реферальной системы (+1 попытка за каждые 10 игр от всех рефералов)
    async with connect_db() as db:
        cur = await db.execute('SELECT referrer_id FROM users WHERE user_id = ?', (user_id,))
        row = await cur.fetchone()
        if row and row[0]:
            referrer_id = row[0]
            now = int(time.time())
            # Получаем текущий счётчик для этой пары
            cur_check = await db.execute(
                'SELECT games_count, notification_3_given FROM ref_games_tracking WHERE referrer_id = ? AND referee_id = ?',
                (referrer_id, user_id))
            check_row = await cur_check.fetchone()
            old_count = check_row[0] if check_row else 0
            notification_3_given = check_row[1] if check_row else 0
            # Обновляем счётчик игр для этой пары
            await db.execute('''
                INSERT INTO ref_games_tracking (referrer_id, referee_id, games_count, last_checked, notification_3_given)
                VALUES (?, ?, 1, ?, 0)
                ON CONFLICT(referrer_id, referee_id)
                DO UPDATE SET games_count = games_count + 1, last_checked = ?
            ''', (referrer_id, user_id, now, now))
            await db.commit()

            # Проверяем если достигли 3 игр и еще не отправляли уведомление
            if old_count < 3 and not notification_3_given:
                await db.execute(
                    'UPDATE ref_games_tracking SET notification_3_given = 1 WHERE referrer_id = ? AND referee_id = ?',
                    (referrer_id, user_id))
                await db.execute('UPDATE users SET promo_free_throws = promo_free_throws + 1, completed_count = completed_count + 1, ref_earned = ref_earned + 1 WHERE user_id = ?',
                                 (referrer_id,))
                await db.commit()
                # Проверяем включены ли уведомления
                cur_notif = await db.execute('SELECT ref_notifications_enabled FROM users WHERE user_id = ?',
                                             (referrer_id,))
                notif_enabled = (await cur_notif.fetchone())[0] if cur_notif else 1
                if notif_enabled:
                    # Получаем информацию о реферале для кликабельного имени
                    ref_name = "пользователь"
                    try:
                        ref_chat = await bot.get_chat(user_id)
                        ref_name = ref_chat.first_name or ref_chat.username or "пользователь"
                        if ref_chat.username:
                            ref_name = f'<a href="https://t.me/{ref_chat.username}">{ref_name}</a>'
                        else:
                            ref_name = f'<a href="tg://user?id={user_id}">{ref_name}</a>'
                    except Exception:
                        ref_name = f'<a href="tg://user?id={user_id}">пользователь</a>'
                    await bot.send_message(referrer_id,
                                           f"<b>{EMOJI['ref']} Новый реферал — {ref_name}!\n\n<blockquote>{EMOJI['podarok1']} Вы получили +1 игру за реферала</blockquote></b>",
                                           parse_mode='HTML', reply_markup=create_close_keyboard(),
                                           disable_web_page_preview=True)

            # Проверяем общее количество игр от всех рефералов
            cur2 = await db.execute('SELECT SUM(games_count) FROM ref_games_tracking WHERE referrer_id = ?',
                                    (referrer_id,))
            total_games = (await cur2.fetchone())[0] or 0

            # Начисляем +1 попытку за каждые 10 игр — только ДЕЛЬТУ с прошлого начисления,
            # иначе total//10 выдавался заново после каждой игры реферала
            throws_total = total_games // 10
            cur3 = await db.execute('SELECT ref_throws_granted FROM users WHERE user_id = ?',
                                    (referrer_id,))
            row3 = await cur3.fetchone()
            throws_granted = row3[0] if row3 else 0
            throws_to_give = throws_total - throws_granted
            if throws_to_give > 0:
                await db.execute('UPDATE users SET promo_free_throws = promo_free_throws + ?, ref_earned = ref_earned + ?, ref_throws_granted = ? WHERE user_id = ?',
                                 (throws_to_give, throws_to_give, throws_total, referrer_id))
                await db.commit()
                # Проверяем включены ли уведомления
                cur_notif = await db.execute('SELECT ref_notifications_enabled FROM users WHERE user_id = ?',
                                             (referrer_id,))
                notif_enabled = (await cur_notif.fetchone())[0] if cur_notif else 1
                if notif_enabled:
                    await bot.send_message(referrer_id,
                                           f"<b>{EMOJI['referals']} Ваши рефералы активны!\n\n<blockquote>{EMOJI['podarok1']} Вы получили +1 игру за новые 10 игр ваших рефералов</blockquote></b>",
                                           parse_mode='HTML', reply_markup=create_close_keyboard(),
                                           disable_web_page_preview=True)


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
    try:
        await callback_query.message.delete()
    except Exception:
        # Если сообщение уже удалено или нет прав
        await callback_query.answer("Сообщение уже удалено", show_alert=False)


@dp.callback_query(F.data.startswith('buy_'))
async def buy_stars(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    amount = int(callback_query.data.split('_')[1])

    from aiogram.types import LabeledPrice
    prices = [LabeledPrice(label=f"{amount} ⭐", amount=amount)]

    try:
        # Create invoice link like in krug - разовый инвойс-линк (не подписка)
        link = await bot.create_invoice_link(
            title="Пополнение Stars",
            description=f"Вы получаете {amount} звёзд",
            payload=f"stars_{amount}",
            currency="XTR",
            prices=prices,
        )
    except Exception as e:
        print(f"Stars invoice link error: {e}")
        await callback_query.answer("Не удалось создать счёт, попробуй позже", show_alert=True)
        return

    kb = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(
                text=f"Пополнить",
                url=link,
                icon_custom_emoji_id="5890925363067886150",
                style="primary"
            )],
            [types.InlineKeyboardButton(text="Назад", callback_data="back",
                                        icon_custom_emoji_id="5258236805890710909")]
        ]
    )

    # Удаляем сообщение пользователя с суммой
    try:
        await callback_query.message.delete()
    except:
        pass

    await callback_query.message.answer(
        f"<b>{EMOJI['balance']} Пополнение {amount} {EMOJI['stars']}\n\n"
        f"{EMOJI['info']} Нажмите кнопку ниже для оплаты</b>",
        reply_markup=kb,
        parse_mode="HTML"
    )
    await callback_query.answer()


# Обработчик успешной оплаты
@dp.pre_checkout_query()
async def process_pre_checkout_query(pre_checkout_query: types.PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


# Обработчик успешной оплаты
@dp.message(F.content_type == ContentType.SUCCESSFUL_PAYMENT)
async def process_successful_payment(message: types.Message):
    user_id = message.from_user.id
    sp = message.successful_payment

    # Parse amount from payload (format: "stars_{amount}")
    try:
        amount = int(sp.invoice_payload.split('_')[1])
    except Exception:
        amount = int(sp.total_amount)  # fallback

    async with connect_db() as db:
        # Обновляем баланс пользователя
        await db.execute(
            "UPDATE users SET balance = balance + ?, total_replenishment = total_replenishment + ? WHERE user_id = ?",
            (amount, amount, user_id))
        await db.commit()

    # Отправляем сообщение пользователю
    await bot.send_message(user_id,
                           f"<b>{EMOJI['da']} Успешное пополнение!\n\n{EMOJI['balance']} Вы получили {amount} {EMOJI['stars']} на баланс</b>",
                           parse_mode='HTML', reply_markup=create_main_keyboard())


def format_wait(wait_time) -> str:
    # Если передали объект timedelta (разницу во времени)
    if hasattr(wait_time, 'total_seconds'):
        total_seconds = int(wait_time.total_seconds())
    else:
        # Если передали уже готовое число
        total_seconds = int(wait_time)

    total_seconds = max(0, total_seconds)

    minutes, seconds = divmod(total_seconds, 60)

    if minutes > 0:
        return f"{minutes} мин {seconds} сек"
    else:
        return f"{seconds} сек"


def create_progress_bar(
        current_xp: int,
        current_league_xp: int,
        next_league_xp: int | None,
        max_xp: int = 150_000,
        segments: int = 10
) -> str:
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


def parse_utc(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def update_gifts_cost(user_id: int, cost: int):
    now = int(time.time())
    async with connect_db() as db:
        await db.execute('UPDATE users SET total_gifts_cost = total_gifts_cost + ? WHERE user_id = ?', (cost, user_id))
        await db.execute('INSERT INTO gift_wins (user_id, amount, created_at) VALUES (?, ?, ?)', (user_id, cost, now))
        await db.commit()


async def count_invited_users(user_id):
    async with connect_db() as db:
        async with db.execute('SELECT COUNT(*) FROM users WHERE referrer_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def count_ref_games_total(user_id):
    async with connect_db() as db:
        async with db.execute('SELECT SUM(games_count) FROM ref_games_tracking WHERE referrer_id = ?',
                              (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row and row[0] else 0


async def count_earned_stars(user_id):
    async with connect_db() as db:
        cur = await db.execute('SELECT ref_earned FROM users WHERE user_id = ?', (user_id,))
        row = await cur.fetchone()
        return row[0] if row and row[0] else 0


async def count_earned_free_throws(user_id):
    async with connect_db() as db:
        # Считаем рефералов которые выполнили условие (3 игры)
        cur1 = await db.execute(
            'SELECT COUNT(*) FROM ref_games_tracking WHERE referrer_id = ? AND notification_3_given = 1', (user_id,))
        refs_completed = (await cur1.fetchone())[0] or 0
        # Считаем игры от всех рефералов
        cur2 = await db.execute('SELECT SUM(games_count) FROM ref_games_tracking WHERE referrer_id = ?', (user_id,))
        total_games = (await cur2.fetchone())[0] or 0
        # +1 за каждого рефера с условием + 1 за каждые 10 игр
        return refs_completed + (total_games // 10)


# Обработчик нажатия на кнопку "Пригласить друга"
@dp.callback_query(lambda c: c.data == 'invite')
async def invite_callback(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    count = await count_invited_users(user_id)
    ref_games_total = await count_ref_games_total(user_id)
    free_throws_earned = await count_earned_free_throws(user_id)
    await callback_query.message.edit_text(
        f"<b>{EMOJI['stars']} Реферальная система\n\n<tg-emoji emoji-id=\"5204136981218495781\">⭐️</tg-emoji> Бонусы за реферала:\n<blockquote>+1 игра за каждого рефа, сыгравшего хотя бы 3 игры\n+1 игра за каждые 10 игр ваших рефералов</blockquote>\n\n<tg-emoji emoji-id=\"5260730055880876557\">🔗</tg-emoji> Ваша реферальная ссылка:\n<blockquote><code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n{EMOJI['referals']} Приглашено реф-ов: {count}\n├ Игры рефералов: {ref_games_total}\n╰─ Заработано игр: {free_throws_earned}</b>",
        parse_mode="HTML", reply_markup=create_backk_keyboard(user_id), disable_web_page_preview=True)


@dp.message(Command("promo"))
async def create_promo(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    args = message.text.split()

    if len(args) not in (4, 5):
        await message.answer(
            "<b>Использование:\n\n"
            "/promo stars 100 50\n"
            "/promo throws 10 50\n"
            "/promo stars 100 50 games:50 (условие — сыграть минимум 50 игр)</b>",
            parse_mode="HTML"
        )
        return

    _, promo_type, amount, activations = args[:4]

    promo_type = promo_type.lower()

    if promo_type not in ("stars", "throws"):
        await message.answer(
            "<b>Тип должен быть:\n\n"
            "stars\n"
            "throws</b>",
            parse_mode="HTML"
        )
        return

    try:
        amount = int(amount)
        activations = int(activations)
    except:
        await message.answer(
            "<b>Количество и сумма должны быть числами.</b>",
            parse_mode="HTML"
        )
        return

    condition_type = None
    condition_value = 0
    if len(args) == 5:
        cond = args[4].strip().lower()
        if ":" in cond:
            cond_type, cond_val = cond.split(":", 1)
            if cond_type == "games":
                try:
                    condition_value = int(cond_val)
                    condition_type = "games"
                except:
                    await message.answer(
                        "<b>Условие games должно быть числом игр, например games:50</b>",
                        parse_mode="HTML"
                    )
                    return
            else:
                await message.answer(
                    "<b>Условие должно быть вида games:<кол-во игр>, например games:50</b>",
                    parse_mode="HTML"
                )
                return
        else:
            await message.answer(
                "<b>Условие должно быть вида games:<кол-во игр>, например games:50</b>",
                parse_mode="HTML"
            )
            return

    code = "".join(
        random.choices(
            string.ascii_uppercase + string.digits,
            k=8
        )
    )

    async with connect_db() as db:

        await db.execute(
            """
            INSERT INTO promo_codes
            (
                code,
                type,
                amount,
                activations,
                condition_type,
                condition_value
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                promo_type,
                amount,
                activations,
                condition_type,
                condition_value
            )
        )

        await db.commit()

    if promo_type == "stars":
        reward = f"{amount} {EMOJI['stars']}"
    else:
        reward = f"{amount} бесплатных попыток"

    if condition_type == "games":
        condition_text = f"\n{EMOJI['eye']} Условие: сыграть минимум <code>{condition_value} игр</code>"
    else:
        condition_text = f"\n{EMOJI['eye']} Условие: без условий"

    await message.answer(
        f"<b>"
        f"{EMOJI['da']} Промокод <code>{code}</code> создан!\n\n"
        f"{EMOJI['eye']} Тип: <code>{promo_type}</code>\n"
        f"{EMOJI['podarok1']} Награда: {reward}\n"
        f"{EMOJI['yes']} Активаций: <code>{activations}</code>"
        f"{condition_text}"
        f"</b>",
        parse_mode="HTML"
    )


@dp.message(Command("delete"))
async def delete_promo(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    args = message.text.split()
    if len(args) < 2:
        await message.answer(
            "<b>Использование:\n\n/delete <code>&lt;ПРОМОКОД&gt;</code></b>",
            parse_mode="HTML"
        )
        return

    code = " ".join(args[1:]).strip().strip('"')

    async with connect_db() as db:
        cur = await db.execute(
            "SELECT code FROM promo_codes WHERE UPPER(code) = UPPER(?)",
            (code,)
        )
        row = await cur.fetchone()
        if not row:
            await message.answer(
                f"<b>{EMOJI['net']} Промокод <code>{code}</code> не найден</b>",
                parse_mode="HTML"
            )
            return

        real_code = row[0]
        await db.execute("DELETE FROM used_promo_codes WHERE code = ?", (real_code,))
        await db.execute("DELETE FROM promo_codes WHERE code = ?", (real_code,))
        await db.commit()

    await message.answer(
        f"<b>{EMOJI['da']} Промокод <code>{real_code}</code> удалён</b>",
        parse_mode="HTML"
    )


class PromoState(StatesGroup):
    waiting_code = State()


class PromoCodeState(StatesGroup):
    waiting_for_promo_code = State()


@dp.callback_query(F.data == "promo")
async def promo(callback: CallbackQuery, state: FSMContext):
    await callback.answer()

    user_id = callback.from_user.id

    # Если есть активный штраф — показываем только штрафных спонсоров
    if await has_active_penalty(user_id):
        kb = await build_penalty_only_keyboard(bot, user_id, callback.message.chat.id)
        await state.clear()
        await callback.message.edit_text(
            f"<b>{EMOJI['net']} У вас есть активный штраф за отписку от спонсоров "
            f"менее чем через 24 часа\n\n"
            f"{EMOJI['invited']} Подпишитесь снова, чтобы иметь возможность "
            f"активировать промокод</b>",
            parse_mode="HTML",
            reply_markup=kb
        )
        return

    if CHANNEL:
        ch = CHANNEL.lstrip("@")
        channel_url = CHANNEL if CHANNEL.startswith("http") else f"https://t.me/{ch}"
        channel_text = f'<a href="{channel_url}">ТЫК</a>'
    else:
        channel_text = "ТЫК"

    text = (
        f"<b>{EMOJI['podarok1']} Промокод\n\n"
        f"{EMOJI['stars']} Введите специальный код, чтобы получить "
        f"звёзды или дополнительные бесплатные попытки!\n\n"
        f"<blockquote>"
        f"{EMOJI['raketa']} Промокоды выходят в нашем канале — {channel_text}"
        f"</blockquote>"
        f"</b>"
    )

    async with connect_db() as db:

        await db.execute(
            """
            UPDATE users
            SET active_message_id = ?
            WHERE user_id = ?
            """,
            (
                callback.message.message_id,
                callback.from_user.id
            )
        )

        await db.commit()

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=create_back_keyboard()
    )

    await state.set_state(PromoState.waiting_code)


@dp.message(PromoState.waiting_code)
async def process_promo(message: Message, state: FSMContext):
    user_id = message.from_user.id
    code = message.text.strip().upper()

    try:
        await message.delete()
    except:
        pass

    async with connect_db() as db:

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

        if active_message_id:
            try:
                await bot.delete_message(
                    chat_id=user_id,
                    message_id=active_message_id
                )
            except:
                pass

        # Уже использовал
        cur = await db.execute(
            """
            SELECT 1
            FROM used_promo_codes
            WHERE user_id = ?
              AND code = ?
            """,
            (user_id, code)
        )

        if await cur.fetchone():
            await state.clear()

            msg = await bot.send_message(
                user_id,
                f"<b>{EMOJI['net']} Вы уже использовали этот промокод</b>",
                parse_mode="HTML",
                reply_markup=back_to_promo_keyboard()
            )

            await db.execute(
                """
                UPDATE users
                SET active_message_id = ?
                WHERE user_id = ?
                """,
                (msg.message_id, user_id)
            )

            await db.commit()
            return

        # Получаем промокод
        cur = await db.execute(
            """
            SELECT
                type,
                amount,
                activations,
                condition_type,
                condition_value
            FROM promo_codes
            WHERE code = ?
            """,
            (code,)
        )

        promo = await cur.fetchone()

        if not promo:
            await state.clear()

            msg = await bot.send_message(
                user_id,
                f"<b>{EMOJI['net']} Промокод не найден</b>",
                parse_mode="HTML",
                reply_markup=back_to_promo_keyboard()
            )

            await db.execute(
                """
                UPDATE users
                SET active_message_id = ?
                WHERE user_id = ?
                """,
                (msg.message_id, user_id)
            )

            await db.commit()
            return

        promo_type, amount, activations, condition_type, condition_value = promo

        if activations <= 0:
            await state.clear()

            msg = await bot.send_message(
                user_id,
                f"<b>{EMOJI['sad']} Промокод уже закончился</b>",
                parse_mode="HTML",
                reply_markup=back_to_promo_keyboard()
            )

            await db.execute(
                """
                UPDATE users
                SET active_message_id = ?
                WHERE user_id = ?
                """,
                (msg.message_id, user_id)
            )

            await db.commit()
            return

        # Проверяем условие активации
        if condition_type == "games" and condition_value > 0:

            cur = await db.execute(
                """
                SELECT COALESCE(games_played, 0)
                FROM users
                WHERE user_id = ?
                """,
                (user_id,)
            )

            row = await cur.fetchone()

            user_games = row[0] if row else 0

            if user_games < condition_value:
                await state.clear()

                msg = await bot.send_message(
                    user_id,
                    f"<b>{EMOJI['net']} Условие не выполнено\n\n"
                    f"{EMOJI['eye']} Для активации этого промокода нужно сыграть "
                    f"минимум {condition_value} раз</b>",
                    parse_mode="HTML",
                    reply_markup=back_to_promo_keyboard()
                )

                await db.execute(
                    """
                    UPDATE users
                    SET active_message_id = ?
                    WHERE user_id = ?
                    """,
                    (msg.message_id, user_id)
                )

                await db.commit()
                return

        # Начисление
        if promo_type == "stars":

            await db.execute(
                """
                UPDATE users
                SET
                    balance = balance + ?,
                    promo_stars = promo_stars + ?,
                    promo_activations = promo_activations + 1
                WHERE user_id = ?
                """,
                (
                    amount,
                    amount,
                    user_id
                )
            )

            reward = f"{amount} {EMOJI['stars']}"

        elif promo_type == "throws":

            await db.execute(
                """
                UPDATE users
                SET
                    promo_free_throws = promo_free_throws + ?,
                    promo_activations = promo_activations + 1
                WHERE user_id = ?
                """,
                (
                    amount,
                    user_id
                )
            )

            reward = f"{amount} бесплатных попыток"

        else:

            await state.clear()

            msg = await bot.send_message(
                user_id,
                "<b>Неизвестный тип промокода.</b>",
                parse_mode="HTML",
                reply_markup=back_to_promo_keyboard()
            )

            await db.execute(
                """
                UPDATE users
                SET active_message_id = ?
                WHERE user_id = ?
                """,
                (msg.message_id, user_id)
            )

            await db.commit()
            return

        # Статистика дня
        if promo_type == "stars":

            await db.execute(
                """
                UPDATE hearts_daily_stats
                SET
                    promo_activations = promo_activations + 1,
                    promo_users = promo_users + 1,
                    promo_stars = promo_stars + ?
                WHERE id = (
                    SELECT id
                    FROM hearts_daily_stats
                    ORDER BY id DESC
                    LIMIT 1
                )
                """,
                (amount,)
            )

        else:

            await db.execute(
                """
                UPDATE hearts_daily_stats
                SET
                    promo_activations = promo_activations + 1,
                    promo_users = promo_users + 1,
                    promo_free_throws = promo_free_throws + ?
                WHERE id = (
                    SELECT id
                    FROM hearts_daily_stats
                    ORDER BY id DESC
                    LIMIT 1
                )
                """,
                (amount,)
            )

        # Минус активация
        await db.execute(
            """
            UPDATE promo_codes
            SET activations = activations - 1
            WHERE code = ?
            """,
            (code,)
        )

        # Записываем использование
        await db.execute(
            """
            INSERT INTO used_promo_codes (user_id, code)
            VALUES (?, ?)
            """,
            (
                user_id,
                code
            )
        )

        await db.commit()

    await state.clear()

    msg = await bot.send_message(
        user_id,
        f"<b>{EMOJI['da']} Промокод активирован!\n\n"
        f"{EMOJI['podarok1']} Получено: {reward}</b>",
        parse_mode="HTML",
        reply_markup=back_to_promo_keyboard()
    )

    async with connect_db() as db:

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


async def show_start_menu(user_id: int):
    balance = await get_user_balance(user_id)
    nft_on = user_nft_mode.get(user_id, False)

    # Авто-проверка подписок убрана — проверка только вручную через кнопку "Проверить"

    caption = (
        f"<b>{EMOJI['pepe']}Подарки за сердца\n\n"
        f"{EMOJI['serdce']} Собери 5 одинаковых сердец и получи крутой подарок!\n"
        f"<a href='https://t.me/{BOT_USERNAME}?start=details'>"
        f"<blockquote>Подробнее</blockquote></a>\n\n"
        f"{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n"
        f"{EMOJI['lineleft']}{''.join(TWIST_HEARTS[color] for color in rolled_colors)}{EMOJI['lineright']}\n"
        f"{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n"
        f"{EMOJI['strelka']} <a href='{Channel_Live}'>Live Выигрыши</a> {EMOJI['tochka']}\n\n"
        f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
    )

    message_id_to_save = None

    # Получаем старый ID сообщения одним запросом
    async with connect_db() as db:
        cur = await db.execute("SELECT active_message_id FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()

        if row and row[0]:
            try:
                # Пытаемся редактировать по старому ID
                await bot.edit_message_text(
                    chat_id=user_id,
                    message_id=row[0],
                    text=caption,
                    parse_mode="HTML",
                    reply_markup=await create_start_keyboard(user_id, nft=nft_on),
                    disable_web_page_preview=True
                )
                message_id_to_save = row[0]
            except Exception:
                # Если редактура упала (сообщение удалено), просто идем дальше
                pass

    # Если ничего не удалось отредактировать — шлем новое сообщение
    if not message_id_to_save:
        msg = await bot.send_message(
            user_id,
            caption,
            parse_mode="HTML",
            reply_markup=await create_start_keyboard(user_id, nft=nft_on),
            disable_web_page_preview=True
        )
        message_id_to_save = msg.message_id

    # Сохраняем актуальный ID в базу
    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET active_message_id = ? WHERE user_id = ?",
            (message_id_to_save, user_id)
        )
        await db.commit()


def back_to_promo_keyboard():
    builder = InlineKeyboardBuilder()

    builder.button(
        text="Назад",
        callback_data="back_to_promo", icon_custom_emoji_id="5258236805890710909"
    )

    return builder.as_markup()


@dp.callback_query(F.data == "back_to_promo")
async def back_to_promo(callback: CallbackQuery, state: FSMContext):
    await state.clear()

    await show_start_menu(
        callback.from_user.id
    )

    await callback.answer()


# Состояния для FSM
class PaymentStates(StatesGroup):
    waiting_for_amount = State()
    stars_for_amount = State()
    waiting_withdraw_confirm = State()


class SpamStates(StatesGroup):
    waiting_for_spam_content = State()
    waiting_for_buttons = State()
    preview_confirmation = State()


class AdminStates(StatesGroup):
    broadcast = State()
    ban_user = State()
    check_user = State()
    user_transactions = State()


# Функция проверки админа
def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID


@dp.callback_query(lambda c: c.data == 'deposit')
async def deposit_callback(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    balance = await get_user_balance(user_id)

    msg = await callback_query.message.edit_text(
        f"<b>{EMOJI['stars']} Пополнение\n\n"
        f"Введите сумму пополнения:\n"
        f"<blockquote>{EMOJI['info']} Мин: 1 {EMOJI['stars1']} "
        f"Макс: 10,000 {EMOJI['stars1']}</blockquote>\n\n"
        f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>",
        parse_mode="HTML",
        reply_markup=create_buy_keyboard()
    )

    await state.set_state(PaymentStates.stars_for_amount)
    await state.update_data(deposit_menu_msg_id=msg.message_id)


@dp.callback_query(lambda c: c.data == 'withdraw')
async def withdraw_callback(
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
        f"<b>{EMOJI['stars']} Вывод звезд\n\n{EMOJI['podarok1']}<i> Подарки отправленные ботом невозможно обменять на звезды, поэтому вывод осуществляется через fragment.com</i>\n\n"
        f"Введите сумму вывода:\n"
        f"<blockquote>{EMOJI['info']} Мин: 50 {EMOJI['stars1']} "
        f"Макс: 10,000 {EMOJI['stars1']}</blockquote>\n\n"
        f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>",
        parse_mode="HTML",
        reply_markup=create_withdraw_keyboard()
    )

    menu_message_id = callback_query.message.message_id
    await state.update_data(withdraw_menu_message_id=menu_message_id)

    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET active_message_id = ? WHERE user_id = ?",
            (menu_message_id, user_id)
        )
        await db.commit()

    await state.set_state(PaymentStates.waiting_for_amount)


async def withdraw_error(user_id: int, text: str, delete_message_id: int | None = None):
    if delete_message_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=delete_message_id)
        except Exception:
            pass

    async with connect_db() as db:
        cur = await db.execute("SELECT active_message_id FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
    main_message_id = row[0] if row else None
    if main_message_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=main_message_id)
        except Exception:
            pass

    await bot.send_message(
        user_id,
        f"<b>{text}</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Главное меню",
                        callback_data="back",
                        icon_custom_emoji_id="5257963315258204021"
                    )
                ]
            ]
        )
    )


@dp.message(PaymentStates.waiting_for_amount)
async def process_withdraw_amount(
        message: types.Message,
        state: FSMContext
):
    user_id = message.from_user.id

    try:
        amount_stars = int(message.text)
    except ValueError:
        await withdraw_error(user_id, f"{EMOJI['net']} Введите целое число.", message.message_id)
        return

    if amount_stars < 50:
        await withdraw_error(user_id, f"{EMOJI['net']} Минимальный вывод 50 {EMOJI['stars']}", message.message_id)
        return

    if amount_stars > 10000:
        await withdraw_error(user_id, f"{EMOJI['net']} Максимальный вывод 10,000 {EMOJI['stars']}", message.message_id)
        return

    balance = await get_user_balance(user_id)
    after_balance = balance - amount_stars

    if after_balance < 0:
        await withdraw_error(user_id, f"{EMOJI['net']} Недостаточно звёзд на балансе", message.message_id)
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

    amount_message_id = data.get("amount_message_id")
    if amount_message_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=amount_message_id)
        except Exception:
            pass

    async with connect_db() as db:
        cur = await db.execute("SELECT active_message_id FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
    main_message_id = row[0] if row else None
    if main_message_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=main_message_id)
        except Exception:
            pass

    balance = await get_user_balance(user_id)

    if amount_stars > balance:
        await bot.send_message(
            user_id,
            f"<b>{EMOJI['net']} Недостаточно баланса\n\n"
            f"┌ {EMOJI['balance']} Баланс — {balance:.0f} {EMOJI['stars']}\n"
            f"└ {EMOJI['withdraw']} Запрошено — {amount_stars} {EMOJI['stars']}</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Главное меню",
                            callback_data="back", icon_custom_emoji_id="5257963315258204021"
                        )
                    ]
                ]
            )
        )
        return

    await minus_user_balance(
        user_id,
        amount_stars
    )

    await bot.send_message(
        user_id,
        f"<b>{EMOJI['withdraw']} Вывод {amount_stars} {EMOJI['stars']} поставлен в очередь</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Главное меню",
                        callback_data="back", icon_custom_emoji_id="5257963315258204021"
                    )
                ]
            ]
        )
    )

    user = callback.from_user

    async with connect_db() as db:
        async with db.execute(
                """
                SELECT
                    total_replenishment,
                    withdrawal,
                    default_throws,
                    premium_throws,
                    free_throws,
                    nft_throws,
                    nft_premium_throws,
                    balance
                FROM users
                WHERE user_id = ?
                """,
                (user.id,)
        ) as cursor:
            user_stats = await cursor.fetchone()

        async with db.execute(
                "SELECT COUNT(*) FROM users WHERE referrer_id = ?",
                (user.id,)
        ) as cursor:
            referrals_count = (await cursor.fetchone())[0]

        async with db.execute(
                "SELECT ref_free_throws FROM users WHERE user_id = ?",
                (user.id,)
        ) as cursor:
            ref_free_throws = (await cursor.fetchone())[0] or 0

        earn = await count_earned_stars(user.id)

        # Статистика подписок на спонсоров (все сервисы)
        subscription_stats_block = await format_subscription_stats_block(bot, user.id)

    (
        user_replenishment,
        user_withdrawn,
        user_default_throws,
        user_premium_throws,
        user_free_throws,
        user_nft_throws,
        user_nft_premium_throws,
        user_balance
    ) = user_stats

    total_throws = (
            user_free_throws +
            user_default_throws +
            user_premium_throws +
            user_nft_throws +
            user_nft_premium_throws
    )

    admin_text = dedent(f"""
    {EMOJI['withdraw']} <b>Новая заявка на вывод

    {EMOJI['eye']} ID: <code>{user.id}</code>
    {EMOJI['user']} Username: @{user.username or 'отсутствует'}

    {EMOJI['balance']} Сумма: {amount_stars} {EMOJI['stars']}

    ━━━━━━━━━━━━━━━

    {EMOJI['stats']} Статистика пользователя

    {EMOJI['deposit']} Пополнения: {user_replenishment or 0}
    {EMOJI['withdraw']} Выводы: {user_withdrawn or 0}

    {EMOJI['referals']} Рефералов: {referrals_count}
    {EMOJI['maxwin']} Заработано с реф-ов: {earn} {EMOJI['stars']}
    {EMOJI['serdce']} Заработано бесплатных игр: {ref_free_throws} {EMOJI['serdce']}

    {EMOJI['serdce1']} Бесплатных прокрутов: {user_free_throws or 0}
    {EMOJI['money1']} Обычных прокрутов: {user_default_throws or 0}
    {EMOJI['money2']} Premium прокрутов: {user_premium_throws or 0}

    {EMOJI['money3']} NFT прокрутов: {user_nft_throws or 0}
    {EMOJI['money4']} NFT Premium прокрутов: {user_nft_premium_throws or 0}</b>

    ━━━━━━━━━━━━━━━

    <b>{EMOJI['total']} Всего прокрутов:</b> {total_throws}

    ━━━━━━━━━━━━━━━

    {subscription_stats_block}
    """)

    admin_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Подтвердить",
                    callback_data=f"admin_accept_{user.id}_{amount_stars}", icon_custom_emoji_id="5260416304224936047"
                ),
                InlineKeyboardButton(
                    text="Отменить",
                    callback_data=f"admin_decline_{user.id}_{amount_stars}", icon_custom_emoji_id="5260342697075416641"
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
    async with connect_db() as db:
        await db.execute(
            """
            UPDATE users
            SET withdrawal = withdrawal + ?
            WHERE user_id = ?
            """,
            (amount, user_id)
        )
        await db.execute(
            "INSERT INTO withdrawal_log (user_id, amount, created_at) VALUES (?, ?, ?)",
            (user_id, amount, int(time.time()))
        )
        await db.commit()


@dp.callback_query(
    lambda c: c.data.startswith("admin_accept_")
)
async def admin_accept(
        callback: types.CallbackQuery
):
    _, _, user_id, amount = callback.data.split("_")

    text = callback.message.html_text

    await callback.message.edit_text(
        text + f"\n\n{EMOJI['da']} <b>Успешный вывод</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[])
    )

    user = await bot.get_chat(int(user_id))

    first_name = user.first_name or f"ID{user.id}"
    if user.username:
        username = f'<a href="tg://user?id={user.id}"><b>{escape(first_name)}</b></a>'
    else:
        username = f"<b>{escape(first_name)}</b>"

    await add_user_withdrawal(
        int(user_id),
        int(amount)
    )

    await bot.send_message(
        int(user_id),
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
        f"{EMOJI['podarok1']} <b>Успешный вывод средств!\n\n"
        f"{EMOJI['user']} Пользователь: {username}\n"
        f"{EMOJI['balance']} Сумма: {amount} {EMOJI['stars']}\n\n"
        f"{EMOJI['meshok']} {amount} {EMOJI['stars']} отправлены на аккаунт пользователя "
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
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[])
    )


@dp.message(PaymentStates.stars_for_amount)
async def process_payment_amount(
        message: Message,
        state: FSMContext
):
    MIN_AMOUNT = 1
    MAX_AMOUNT = 10_000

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
            f"{EMOJI['info']} <b><i>Максимальная сумма — {MAX_AMOUNT:,} {EMOJI['stars']}</i></b>",
            parse_mode="HTML",
            reply_markup=create_back_keyboard()
        )
        return

    from aiogram.types import LabeledPrice
    prices = [LabeledPrice(label=f"{amount} ⭐", amount=amount)]

    try:
        # Create invoice link like in krug - разовый инвойс-линк (не подписка)
        link = await bot.create_invoice_link(
            title="Пополнение Stars",
            description=f"Вы получаете {amount} звёзд",
            payload=f"stars_{amount}",
            currency="XTR",
            prices=prices,
        )
    except Exception as e:
        print(f"Stars invoice link error: {e}")
        await message.reply(
            f"{EMOJI['info']} <b><i>Не удалось создать счёт, попробуй позже</i></b>",
            parse_mode="HTML",
            reply_markup=create_back_keyboard()
        )
        return

    # Get saved deposit menu message ID
    data = await state.get_data()
    deposit_menu_msg_id = data.get('deposit_menu_msg_id')

    kb = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(
                text=f"Пополнить",
                url=link,
                icon_custom_emoji_id="5890925363067886150",
                style="primary"
            )],
            [types.InlineKeyboardButton(text="Назад", callback_data="back",
                                        icon_custom_emoji_id="5258236805890710909")]
        ]
    )

    # Удаляем сообщение пользователя с суммой
    try:
        await message.delete()
    except:
        pass

    # Удаляем старое меню пополнения
    if deposit_menu_msg_id:
        try:
            await bot.delete_message(message.chat.id, deposit_menu_msg_id)
        except:
            pass

    await message.answer(
        f"<b>{EMOJI['balance']} Пополнение {amount} {EMOJI['stars']}\n\n"
        f"{EMOJI['info']} Нажмите кнопку ниже для оплаты</b>",
        reply_markup=kb,
        parse_mode="HTML"
    )

    await state.clear()


# Обработчик нажатия на кнопку "Назад"
@dp.callback_query(lambda c: c.data == 'back')
async def back_callback(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    username = callback_query.from_user.first_name
    await state.clear()

    async with connect_db() as db:
        async with db.execute('SELECT * FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                # Если пользователя нет, добавляем новую запись
                await db.execute('INSERT INTO users (user_id, username) VALUES (?, ?)', (user_id, username))
                await db.commit()

    # Получаем баланс пользователя
    balance = await get_user_balance(user_id)

    caption = f"<b>{EMOJI['pepe']} Подарки за сердца \n\n{EMOJI['serdce']} Собери 5 одинаковых сердец и получи крутой подарок!\n<a href='t.me/{BOT_USERNAME}?start=details'><blockquote>Подробнее</blockquote></a>\n\n{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n{EMOJI['lineleft']}{''.join([TWIST_HEARTS[color] for color in rolled_colors])}{EMOJI['lineright']}\n{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n{EMOJI['strelka']} <a href='{Channel_Live}'>Live Выигрыши</a> {EMOJI['tochka']}\n\n{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
    # Редактируем текущее сообщение
    await callback_query.message.edit_text(
        caption,
        parse_mode="HTML",
        reply_markup=await create_start_keyboard(user_id, nft=user_nft_mode.get(user_id, False)),
        disable_web_page_preview=True
    )
    await state.clear()

    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET active_message_id = ? WHERE user_id = ?",
            (callback_query.message.message_id, user_id)
        )
        await db.commit()


async def update_user_balance(user_id, amount):
    async with connect_db() as db:
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def minus_user_balance(user_id, amount):
    async with connect_db() as db:
        await db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


# Обработчик нажатия на кнопку "Назад"
@dp.callback_query(lambda c: c.data == 'backmain')
async def backmain_callback(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    username = callback_query.from_user.username

    async with connect_db() as db:
        async with db.execute('SELECT * FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                # Если пользователя нет, добавляем новую запись
                await db.execute('INSERT INTO users (user_id, username) VALUES (?, ?)', (user_id, username))
                await db.commit()

    # Получаем баланс пользователя
    balance = await get_user_balance(user_id)

    caption = f"<b>{EMOJI['pepe']} Подарки за сердца \n\n{EMOJI['serdce']} Собери 5 одинаковых сердец и получи крутой подарок!\n<a href='t.me/{BOT_USERNAME}?start=details'><blockquote>подробнее</blockquote></a>\n\n{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n{EMOJI['lineleft']}{''.join([TWIST_HEARTS[color] for color in rolled_colors])}{EMOJI['lineright']}\n{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
    await bot.send_message(user_id, caption, parse_mode="HTML",
                           reply_markup=await create_start_keyboard(user_id, nft=user_nft_mode.get(user_id, False)))


async def collect_old_stats():
    now = int(time.time())

    start = now - 172800
    end = now - 86400

    async with connect_db() as db:
        async def get_value(query, params=()):
            cur = await db.execute(
                query,
                params
            )

            result = await cur.fetchone()

            return result[0] if result and result[0] is not None else 0

        # ==========================
        # ПОЛЬЗОВАТЕЛИ
        # ==========================

        old_users = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE datetime(registration_date)
            BETWEEN datetime('now','-2 day')
            AND datetime('now','-1 day')
        """)

        old_ref_users = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id IS NOT NULL
            AND datetime(registration_date)
            BETWEEN datetime('now','-2 day')
            AND datetime('now','-1 day')
        """)

        old_no_ref_users = old_users - old_ref_users

        # ==========================
        # HEARTS DAILY STATS
        # ==========================

        old_games = await get_value("""
            SELECT games
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_wins = await get_value("""
            SELECT wins
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_losses = await get_value("""
            SELECT losses
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_gifts_cost = await get_value("""
            SELECT total_gifts_cost
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_default_throws = await get_value("""
            SELECT default_throws
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_premium_throws = await get_value("""
            SELECT premium_throws
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_nft_throws = await get_value("""
            SELECT nft_throws
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_nft_premium_throws = await get_value("""
            SELECT nft_premium_throws
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_profit = (
                old_default_throws * 1 +
                old_premium_throws * 2 +
                old_nft_throws * 5 +
                old_nft_premium_throws * 10
        )

        old_replenishment = await get_value("""
            SELECT replenishment
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_withdrawal = await get_value("""
            SELECT withdrawal
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_net_profit = (
                old_replenishment -
                old_withdrawal -
                old_gifts_cost
        )

        # ==========================
        # ПРИПИСКА
        # ==========================

        old_profile_received = await get_value("""
            SELECT profile_received
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_profile_removed = await get_value("""
            SELECT profile_removed
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_profile_returned = await get_value("""
            SELECT profile_returned
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_profile_active = await get_value("""
            SELECT profile_active
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        # ==========================
        # ПРОМОКОДЫ
        # ==========================

        old_promo_activations = await get_value("""
            SELECT promo_activations
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_promo_users = await get_value("""
            SELECT promo_users
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_promo_stars = await get_value("""
            SELECT promo_stars
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

        old_promo_free = await get_value("""
            SELECT promo_free_throws
            FROM hearts_daily_stats
            WHERE created_at BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start, end))

    return {

        "new_users": old_users,

        "ref_users": old_ref_users,

        "no_ref_users": old_no_ref_users,

        "games": old_games,

        "wins": old_wins,

        "losses": old_losses,

        "gifts_cost": old_gifts_cost,

        "profit": old_profit,

        "replenishment": old_replenishment,

        "withdrawal": old_withdrawal,

        "net_profit": old_net_profit,

        "profile_received": old_profile_received,

        "profile_removed": old_profile_removed,

        "profile_returned": old_profile_returned,

        "profile_active": old_profile_active,

        "promo_activations": old_promo_activations,

        "promo_users": old_promo_users,

        "promo_stars": old_promo_stars,

        "promo_free": old_promo_free,

    }


async def collect_daily_stats():
    now = int(time.time())

    start = now - 86400

    async with connect_db() as db:
        async def get_value(query, params=()):
            cur = await db.execute(
                query,
                params
            )

            result = await cur.fetchone()

            return result[0] if result and result[0] is not None else 0

        # ==========================
        # ПОЛЬЗОВАТЕЛИ
        # ==========================

        new_users = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE datetime(registration_date) >= datetime('now','-1 day')
        """)

        ref_users = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id IS NOT NULL
            AND datetime(registration_date) >= datetime('now','-1 day')
        """)

        no_ref_users = new_users - ref_users

        total_users = await get_value("""
            SELECT COUNT(*)
            FROM users
        """)

        # ==========================
        # HEARTS
        # ==========================

        games = await get_value("""
            SELECT games
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        wins = await get_value("""
            SELECT wins
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        losses = await get_value("""
            SELECT losses
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        default_throws = await get_value("""
            SELECT default_throws
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        premium_throws = await get_value("""
            SELECT premium_throws
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        nft_throws = await get_value("""
            SELECT nft_throws
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        nft_premium_throws = await get_value("""
            SELECT nft_premium_throws
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        gifts_cost = await get_value("""
            SELECT COALESCE(SUM(total_gifts_cost),0)
            FROM users
        """)

        profit = (
                default_throws * 1 +
                premium_throws * 2 +
                nft_throws * 5 +
                nft_premium_throws * 10
        )

        replenishment = await get_value("""
            SELECT COALESCE(SUM(total_replenishment),0)
            FROM users
        """)

        withdrawal = await get_value("""
            SELECT COALESCE(SUM(withdrawal),0)
            FROM users
        """)

        net_profit = (
                replenishment -
                withdrawal -
                gifts_cost
        )

        # ==========================
        # ПРИПИСКА
        # ==========================

        profile_received = await get_value("""
            SELECT profile_received
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        profile_removed = await get_value("""
            SELECT profile_removed
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        profile_returned = await get_value("""
            SELECT profile_returned
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        profile_active = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 1
        """)

        # ==========================
        # ПРОМОКОДЫ
        # ==========================

        promo_activations = await get_value("""
            SELECT promo_activations
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        promo_users = await get_value("""
            SELECT promo_users
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        promo_stars = await get_value("""
            SELECT promo_stars
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

        promo_free = await get_value("""
            SELECT promo_free_throws
            FROM hearts_daily_stats
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (start,))

    return {

        "new_users": new_users,

        "ref_users": ref_users,

        "no_ref_users": no_ref_users,

        "total_users": total_users,

        "games": games,

        "wins": wins,

        "losses": losses,

        "default_throws": default_throws,

        "premium_throws": premium_throws,

        "nft_throws": nft_throws,

        "nft_premium_throws": nft_premium_throws,

        "gifts_cost": gifts_cost,

        "profit": profit,

        "replenishment": replenishment,

        "withdrawal": withdrawal,

        "net_profit": net_profit,

        "profile_received": profile_received,

        "profile_removed": profile_removed,

        "profile_returned": profile_returned,

        "profile_active": profile_active,

        "promo_activations": promo_activations,

        "promo_users": promo_users,

        "promo_stars": promo_stars,

        "promo_free": promo_free,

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


@dp.message(Command("go_hearts"))
async def go_hearts_command(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    print("HEARTS GO START")

    try:

        print("COLLECT HEARTS TODAY")

        today = await collect_daily_stats()

        print("HEARTS TODAY OK")
        print(today)

        print("COLLECT HEARTS OLD")

        old = await collect_old_stats()

        print("HEARTS OLD OK")
        print(old)

        text = f"""
<b>❤️ ТЕСТ HEARTS REPORT


🎮 ИГРЫ

Всего:
{today.get('games', 0)}

Победы:
{today.get('wins', 0)}

Поражения:
{today.get('losses', 0)}


🎁 ПРИЗЫ

Стоимость призов:
{today.get('gifts_cost', 0)}


💰 ФИНАНСЫ

Профит:
{today.get('profit', 0)}

Пополнения:
{today.get('replenishment', 0)}

Выводы:
{today.get('withdrawal', 0)}

Чистая прибыль:
{today.get('net_profit', 0)}


📊 СРАВНЕНИЕ

Игры:
{compare(
            today.get('games', 0),
            old.get('games', 0)
        )}

Профит:
{compare(
            today.get('profit', 0),
            old.get('profit', 0)
        )}

</b>
"""

        print("SEND HEARTS MESSAGE")

        await bot.send_message(
            ADMIN_ID,
            text,
            parse_mode="HTML"
        )

        print("HEARTS SEND OK")


    except Exception as e:

        print("HEARTS GO ERROR:")
        print(e)

        await message.answer(
            f"Ошибка Hearts:\n<code>{e}</code>",
            parse_mode="HTML"
        )


async def hearts_daily_report():
    moscow = ZoneInfo("Europe/Moscow")

    while True:

        now = datetime.now(moscow)

        target = now.replace(
            hour=20,
            minute=0,
            second=0,
            microsecond=0
        )

        if now >= target:
            target += timedelta(days=1)

        await asyncio.sleep(
            (target - now).total_seconds()
        )

        today = await collect_daily_stats()

        old = await collect_old_stats()

        text = f"""
<b>{EMOJI['stats']} HEARTS СТАТИСТИКА 24 ЧАСА


{EMOJI['referals']} ПОЛЬЗОВАТЕЛИ
├ Новые: {today['users']} ({compare(today['users'], old['users'])})
└ Рефералы:
  {today['referrals']} ({compare(today['referrals'], old['referrals'])})


{EMOJI['balance']} <b>ФИНАНСЫ</b>
├ Пополнения: {today['replenishment']} {EMOJI['stars']} ({compare(today['replenishment'], old['replenishment'])})
├ Выводы: {today['withdrawal']} {EMOJI['stars']} ({compare(today['withdrawal'], old['withdrawal'])})
├ Выигрыши: {today['gifts_cost']} {EMOJI['stars']} ({compare(today['gifts_cost'], old['gifts_cost'])})
├ Проигрыши: {today['profit']} {EMOJI['stars']} ({compare(today['profit'], old['profit'])})
└ Чистая прибыль:
  {today['net_profit']} {EMOJI['stars']} ({compare(today['net_profit'], old['net_profit'])})


{EMOJI['stats1']} ИГРЫ
├ Игр: {today['games']} ({compare(today['games'], old['games'])})
├ Побед: {today['wins']} ({compare(today['wins'], old['wins'])})
└ Проигрышей:
  {today['losses']} ({compare(today['losses'], old['losses'])})


{EMOJI['serdce2']} БРОСКИ
├ Бесплатных: {today['free_throws']} ({compare(today['free_throws'], old['free_throws'])})
├ Обычных: {today['default_throws']} ({compare(today['default_throws'], old['default_throws'])})
├ Premium: {today['premium_throws']} ({compare(today['premium_throws'], old['premium_throws'])})
├ NFT: {today['nft_throws']} ({compare(today['nft_throws'], old['nft_throws'])})
└ NFT Premium:
  {today['nft_premium_throws']} ({compare(today['nft_premium_throws'], old['nft_premium_throws'])})


{EMOJI['bonus']} ПРИПИСКА

├ Активно сейчас: {today['profile_active']}
├ Получили: {today['profile_received']} ({compare(today['profile_received'], old['profile_received'])})
├ Сняли: {today['profile_removed']} ({compare(today['profile_removed'], old['profile_removed'])})
└ Вернули:{today['profile_returned']} ({compare(today['profile_returned'], old['profile_returned'])})
</b>
"""

        await bot.send_message(
            ADMIN_ID,
            text,
            parse_mode="HTML"
        )


# Команда /spam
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


# Обработчик отмены
@dp.message(Command("cancel"))
async def cancel_spam(message: Message, state: FSMContext):
    """Отмена рассылки"""
    current_state = await state.get_state()
    if current_state is None:
        return

    if is_admin(message.from_user.id):
        await state.clear()
        await message.answer("❌ Рассылка отменена.")


# Обработчик контента для рассылки
@dp.message(SpamStates.waiting_for_spam_content)
async def process_spam_content(message: Message, state: FSMContext, bot):
    """Обработка контента для рассылки"""
    if not is_admin(message.from_user.id):
        await state.clear()
        return

    # Сохраняем данные сообщения
    original_text = message.html_text if message.html_text else message.text
    processed_text = process_premium_emojis(original_text) if original_text else original_text

    spam_data = {
        "text": processed_text,
        "parse_mode": "HTML" if message.html_text else None,
        "message_id": message.message_id,
        "chat_id": message.chat.id,
        "user_id": message.from_user.id
    }

    # Обрабатываем медиа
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

    # Сохраняем в состояние
    await state.update_data(spam_data=spam_data)

    # Создаем клавиатуру для выбора - добавить кнопки или нет
    builder = InlineKeyboardBuilder()
    builder.button(text="Добавить кнопки", callback_data="add_buttons",
                   icon_custom_emoji_id="5258165702707125574")
    builder.button(text="Без кнопок", callback_data="no_buttons",
                   icon_custom_emoji_id="5260249440450520061")
    builder.button(text="Отменить", callback_data="cancel_spam", icon_custom_emoji_id="5260342697075416641")
    builder.adjust(2, 1)

    # Отправляем предпросмотр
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
        print(f"Ошибка при создании предпросмотра: {e}")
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
        f"<code>URL|текст|emoji_id</code> или <code>CALLBACK|текст|emoji_id|callback_data</code>\n\n"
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
        print(f"Ошибка при создании предпросмотра: {e}")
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
        await message.answer(f"{EMOJI['krest']} Данные для рассылки не найдены.", parse_mode="HTML")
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
        print(f"Ошибка при создании предпросмотра: {e}")
        await message.answer(
            f"❌ Ошибка при создании предпросмотра: {str(e)}",
            parse_mode="HTML"
        )


# Обработчик подтверждения рассылки
@dp.callback_query(SpamStates.preview_confirmation, F.data == "confirm_spam")
async def confirm_spam(callback: CallbackQuery, state: FSMContext, bot):
    """Подтверждение и начало рассылки"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет прав", show_alert=True)
        return

    await callback.answer()

    # Получаем данные из состояния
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

    # Отправляем сообщение о начале рассылки
    status_message = await callback.message.answer(
        f"{EMOJI['tg']} <b>Начинаю рассылку...</b>\n\n"
        f"{EMOJI['eye']} Статус: <code>0/0</code>\n\n"
        f"{EMOJI['galka']} Успешно: <code>0</code>\n"
        f"{EMOJI['krest']} Ошибок: <code>0</code>",
        parse_mode="HTML"
    )

    # Получаем всех пользователей из БД
    users = await get_all_users()
    total_users = len(users)

    if total_users == 0:
        await status_message.edit_text("❌ В базе данных нет пользователей.")
        await state.clear()
        return

    success_count = 0
    error_count = 0

    # Функция отправки сообщения пользователю
    async def send_to_user(user_id: int):
        nonlocal success_count, error_count
        try:
            # Определяем parse_mode для всех типов сообщений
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
            else:  # text message
                await bot.send_message(
                    chat_id=user_id,
                    text=spam_data["text"],
                    parse_mode=parse_mode,
                    reply_markup=reply_markup
                )
            success_count += 1
            return True
        except Exception as e:
            print(f"Ошибка при отправке пользователю {user_id}: {e}")
            error_count += 1
            return False

    # Рассылка с обновлением статуса
    for i, user_id in enumerate(users, 1):
        await send_to_user(user_id)

        # Обновляем статус каждые 10 отправок или в конце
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

            # Небольшая задержка, чтобы не превысить лимиты Telegram
            await asyncio.sleep(0.1)

    # Финальное сообщение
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


# Обработчик отмены рассылки
@dp.callback_query(SpamStates.preview_confirmation, F.data == "cancel_spam")
async def cancel_spam_callback(callback: CallbackQuery, state: FSMContext):
    """Отмена рассылки из предпросмотра"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет прав", show_alert=True)
        return

    await callback.answer("❌ Рассылка отменена")
    await callback.message.delete()
    await state.clear()


# Функция для получения всех пользователей из БД
async def get_all_users():
    """Получает список всех user_id из базы данных"""
    users = []
    try:
        async with connect_db() as db:
            async with db.execute('SELECT user_id FROM users') as cursor:
                rows = await cursor.fetchall()
                users = [row[0] for row in rows if row[0]]
    except Exception as e:
        print(f"Ошибка при получении пользователей из БД: {e}")
    return users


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


@dp.message(Command("profile_stats"))
async def profile_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    now = int(time.time())

    async with connect_db() as db:
        # всего получили бонус
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_enabled = 1
               OR profile_bonus_was_removed = 1
               OR profile_bonus_returned = 1
        """)
        total_received = (await cur.fetchone())[0]

        # сейчас активна приписка
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_enabled = 1
        """)
        active_bonus = (await cur.fetchone())[0]

        # сняли приписку
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_was_removed = 1
        """)
        removed_bonus = (await cur.fetchone())[0]

        # вернули приписку
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_returned = 1
        """)
        returned_bonus = (await cur.fetchone())[0]

        # никогда не ставили
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_enabled = 0
              AND profile_bonus_was_removed = 0
              AND profile_bonus_returned = 0
        """)
        never_bonus = (await cur.fetchone())[0]

        # всего пользователей
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
        """)
        total_users = (await cur.fetchone())[0]

        # приписка меньше 24 часов
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_enabled = 1
              AND (? - last_profile_bonus) < 86400
        """, (now,))
        less_24h = (await cur.fetchone())[0]

        # приписка больше 24 часов
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_enabled = 1
              AND last_profile_bonus > 0
              AND (? - last_profile_bonus) >= 86400
        """, (now,))
        more_24h = (await cur.fetchone())[0]

        # ---- БОНУС ЗА АКТИВНОСТЬ И ШТРАФ ЗА ПРИПИСКУ ----

        # получили бонус сегодня
        cur = await db.execute("""
            SELECT COUNT(*) FROM users WHERE activity_bonus_claimed = 1
        """)
        claimed_today = (await cur.fetchone())[0]

        # серия >= 7 (максимальная награда)
        cur = await db.execute("""
            SELECT COUNT(*) FROM users WHERE activity_streak >= 7
        """)
        streak_ge7 = (await cur.fetchone())[0]

        # максимальная серия сейчас
        cur = await db.execute("""
            SELECT COALESCE(MAX(activity_streak), 0) FROM users
        """)
        max_streak = (await cur.fetchone())[0]

        # под контролем приписки (получили бонус, приписка на месте)
        cur = await db.execute("""
            SELECT COUNT(*) FROM bio_penalty WHERE status = 'none'
        """)
        bp_none = (await cur.fetchone())[0]

        # в предупреждении (15 минут на возврат приписки)
        cur = await db.execute("""
            SELECT COUNT(*) FROM bio_penalty WHERE status = 'warning'
        """)
        bp_warning = (await cur.fetchone())[0]

        # оштрафованы (серия сброшена)
        cur = await db.execute("""
            SELECT COUNT(*) FROM bio_penalty WHERE status = 'penalty'
        """)
        bp_penalty = (await cur.fetchone())[0]

        # оштрафованы за последние 24 часа
        cur = await db.execute("""
            SELECT COUNT(*) FROM bio_penalty
            WHERE status = 'penalty' AND penalty_ts > 0 AND (? - penalty_ts) < 86400
        """, (now,))
        bp_penalty_24h = (await cur.fetchone())[0]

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
├ Никогда не ставили:
│ {never_bonus}
│
├ Приписка меньше 24 часов:
│ {less_24h}
│
├ Приписка больше 24 часов:
│ {more_24h}
│
├ ═══ БОНУС ЗА АКТИВНОСТЬ ═══
│
├ Получили бонус сегодня:
│ {claimed_today}
│
├ Серия ≥7 (макс. награда):
│ {streak_ge7}
│
├ Макс. серия сейчас:
│ {max_streak}
│
├ Под контролем приписки:
│ {bp_none}
│
├ В предупреждении (15 мин):
│ {bp_warning}
│
├ Оштрафованы:
│ {bp_penalty}
│
├ Оштрафованы за 24ч:
│ {bp_penalty_24h}
│
└ Всего пользователей:
  {total_users}

</b>
""",
        parse_mode="HTML"
    )


@dp.message(Command("promo_stats"))
async def promo_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    async with connect_db() as db:

        # всего промокодов
        cur = await db.execute("""
            SELECT COUNT(*)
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
            SELECT COUNT(*)
            FROM used_promo_codes
        """)
        total_uses = (await cur.fetchone())[0]

        # уникальные пользователи
        cur = await db.execute("""
            SELECT COUNT(DISTINCT user_id)
            FROM used_promo_codes
        """)
        total_users = (await cur.fetchone())[0]

        # выдано звезд
        cur = await db.execute("""
            SELECT COALESCE(SUM(promo_stars), 0)
            FROM users
        """)
        stars_amount = (await cur.fetchone())[0]

        # выдано попыток
        cur = await db.execute("""
            SELECT COALESCE(SUM(promo_free_throws), 0)
            FROM users
        """)
        throws_amount = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COALESCE(SUM(stars), 0)
            FROM top_rewards_log
        """)
        top_rewards = (await cur.fetchone())[0]

        # Статистика бонуса за активность
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE activity_bonus_max_claimed > 0
        """)
        activity_bonus_users = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COALESCE(SUM(activity_bonus_claimed), 0)
            FROM users
        """)
        activity_bonus_total = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COALESCE(MAX(activity_streak), 0)
            FROM users
        """)
        activity_bonus_max_streak = (await cur.fetchone())[0]

        # Распределение по дням серии: день N — те, кто забрал бонус на серии >= N
        streak_distribution = {}
        for day in range(1, 8):
            cur = await db.execute(f"""
                SELECT COUNT(*)
                FROM users
                WHERE activity_bonus_max_claimed >= {day}
            """)
            streak_distribution[day] = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE activity_bonus_max_claimed >= 7
        """)
        streak_7_plus = (await cur.fetchone())[0]

    text = (
        f"<b>{EMOJI['stats']} СТАТИСТИКА ПРОМОКОДОВ\n\n"

        f"{EMOJI['podarok1']} ПРОМОКОДЫ\n"
        f"├ Всего создано: {total_promos}\n"
        f"└ Всего активаций: {total_uses}\n\n"

        f"{EMOJI['stars']} ЗВЁЗДЫ\n"
        f"└ Выдано: {stars_amount} {EMOJI['stars']}\n\n"

        f"{EMOJI['serdce']} БЕСПЛАТНЫЕ ПОПЫТКИ\n"
        f"└ Выдано: {throws_amount}\n\n"

        f"{EMOJI['kubok']} НАГРАДЫ ЗА ТОП\n"
        f"└ Выдано реальным игрокам: {top_rewards} {EMOJI['stars']}\n\n"

        f"{EMOJI['bonus']} БОНУС ЗА АКТИВНОСТЬ\n"
        f"├ Получили хотя бы раз: {activity_bonus_users}\n"
        f"├ Всего получено попыток: {activity_bonus_total}\n"
        f"├ Максимальная серия: {activity_bonus_max_streak} дней\n"
        f"└ Распределение по дням:\n"
    )

    for day in range(1, 7):
        text += f"   {day} день: {streak_distribution[day]}\n"
    text += f"   7+ дней: {streak_7_plus}\n\n"

    text += (
        f"{EMOJI['referals']} ПОЛЬЗОВАТЕЛИ\n"
        f"└ Использовали: {total_users}\n\n"

        f"{EMOJI['eye']} АКТИВНЫЕ ПРОМОКОДЫ\n"
    )

    if active_promos:

        for code, promo_type, amount, activations in active_promos:

            if promo_type == "stars":
                reward = f"{amount} {EMOJI['stars']}"
            else:
                reward = f"{amount} попыток"

            text += (
                f"\n<code>{code}</code>\n"
                f"├ Тип: {promo_type}\n"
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


def _sponsor_link_type_label(url: str) -> str:
    """Человекочитаемый тип ссылки для /check."""
    lower = url.lower()
    path_no_query = url.split("?", 1)[0].rstrip("/")
    if "startapp" in lower or path_no_query.endswith("/app"):
        return "веб-апп"
    if path_no_query.rsplit("/", 1)[-1].startswith("+"):
        return "канал (приватный)"
    return "бот/канал"


def _is_bot_or_miniapp(url: str) -> bool:
    """Бот или мини-апп — к ним неприменимы «отписки/вернул/штраф»."""
    lower = url.lower()
    path_no_query = url.split("?", 1)[0].rstrip("/")
    if "startapp" in lower or path_no_query.endswith("/app"):
        return True
    last = path_no_query.rsplit("/", 1)[-1]
    if last.startswith("+"):
        return False
    return last.lower().endswith("bot")


async def check_sponsor_link(message: Message, arg: str):
    """Статистика по конкретной ссылке-спонсору (OWN или PiarFlow)."""
    arg = arg.strip()

    own_row = await own_core.sponsor_row_by_url_or_chat(arg, arg)

    if own_row:
        stype, title, url, chat_id, check_required, enabled = own_row
        ident = (chat_id or "").strip()
        display_url = url or chat_id or arg
        if not ident:
            await message.answer("⚠️ У OWN-спонсора не задан chat_id — статистика по нему недоступна.",
                                 parse_mode="HTML")
            return
        q = '"' + ident + '"'
        async with connect_db() as db:
            async def cnt(query, params=()):
                async with db.execute(query, params) as c:
                    r = await c.fetchone()
                    return r[0] if r else 0

            # «Выполнено» = completed-события по ссылке (удержано 24ч),
            # «Всего» = уникальные подписки (completed), без returned
            # (returned — повторная подписка после отписки, не новый спонсор).
            # «Активные» = уникальные подписанные сейчас: completed − unsubscribed + returned.
            own_done = await cnt(
                "SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='completed' AND link=?", (ident,))
            own_unsub_link = await cnt(
                "SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='unsubscribed' AND link=?",
                (ident,))
            own_returned_link = await cnt(
                "SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='returned' AND link=?", (ident,))
            own_total = own_done
        active_now = max(0, own_done - own_unsub_link + own_returned_link)
        state = "🟢 включён" if enabled else "⚪ отключён"
        type_label = {"channel": "канал", "bot": "бот", "webapp": "веб-апп"}.get(stype, stype)
        check_label = "проверяется" if check_required else "по доверию"
        show_penalty = stype not in ("bot", "webapp")
        text = (
            f"<b>{EMOJI['link']} OWN-спонсор</b>\n"
            f"URL: {display_url}\n"
            f"Тип: {type_label} · {check_label} · {state}\n\n"
            f"<b>{EMOJI['stats']} Статистика</b>\n"
            f"{render_subscription_stats(
                0, 0, 0, 0, 0, 0,
                own_total, active_now, own_done, 0, 0, 0,
                show_penalty=show_penalty,
                block="own"
            )}"
        )
        await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)
        return

    # PiarFlow-ссылка
    url = arg
    q = '"' + url + '"'
    qs = '"' + url + '": '
    async with connect_db() as db:
        async def cnt(query, params=()):
            async with db.execute(query, params) as c:
                r = await c.fetchone()
                return r[0] if r else 0

        # «Всего» = события подтверждений по ссылке (subscribed+not_counted),
        # без returned (не новый спонсор).
        issued = await cnt("""
            SELECT COUNT(*) FROM subscription_stats
            WHERE type='piarflow' AND action IN ('subscribed','not_counted') AND link=?
        """, (url,))
        subscribed = await cnt("SELECT COUNT(*) FROM users WHERE instr(sponsor_statuses, ?) > 0",
                               (qs + '"subscribed"',))
        active_not_counted = await cnt("SELECT COUNT(*) FROM users WHERE instr(sponsor_statuses, ?) > 0",
                                       (qs + '"not_counted"',))
        completed = await cnt(
            "SELECT COUNT(*) FROM subscription_stats WHERE type='piarflow' AND action='completed' AND link=?", (url,))
        not_counted = await cnt(
            "SELECT COUNT(*) FROM subscription_stats WHERE type='piarflow' AND action='not_counted' AND link=?", (url,))
        unsubscribed = await cnt(
            "SELECT COUNT(*) FROM subscription_stats WHERE type='piarflow' AND action='unsubscribed' AND link=?",
            (url,))
        returned = await cnt(
            "SELECT COUNT(*) FROM subscription_stats WHERE type='piarflow' AND action='returned' AND link=?", (url,))
        unsubscribed_free = await cnt(
            "SELECT COUNT(*) FROM subscription_stats WHERE type='piarflow' AND action='unsubscribed_free' AND link=?",
            (url,))

    active = subscribed + active_not_counted
    label = _sponsor_link_type_label(url)
    show_penalty = not _is_bot_or_miniapp(url)
    text = (
        f"<b>{EMOJI['link']} Спонсор PiarFlow</b>\n"
        f"URL: {url}\n"
        f"Тип: {label}\n\n"
        f"{render_subscription_stats(
            issued, active, completed, not_counted, unsubscribed, returned,
            0, 0, 0, 0, 0, 0,
            unsubscribed_free, subscribed, active_not_counted,
            show_penalty=show_penalty,
            block="pf"
        )}"
    )
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


@dp.message(Command("stats"))
async def admin_command(message: Message):
    """Admin panel entry point"""
    if message.from_user.id != ADMIN_ID:
        return
    
    # Delete user's command message
    try:
        await message.delete()
    except:
        pass

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Статистика", callback_data="admin_overview", icon_custom_emoji_id="5258330865674494479"),
        InlineKeyboardButton(text="Пользователи", callback_data="admin_users_stats", icon_custom_emoji_id="5348085180965888383")
    )
    kb.row(
        InlineKeyboardButton(text="Контент", callback_data="admin_content", icon_custom_emoji_id="5258508428212445001"),
        InlineKeyboardButton(text="Рефералка", callback_data="admin_refs", icon_custom_emoji_id="5345899231590789685")
    )
    kb.row(
        InlineKeyboardButton(text="Бонус", callback_data="admin_bonus", icon_custom_emoji_id="5278467510604160626"),
        InlineKeyboardButton(text="Спонсоры", callback_data="admin_sponsors", icon_custom_emoji_id="5346047231868842344")
    )
    kb.row(
        InlineKeyboardButton(text="Финансы", callback_data="admin_finance", icon_custom_emoji_id="5260221883940347555"),
        InlineKeyboardButton(text="Топы", callback_data="admin_tops", icon_custom_emoji_id="5348375383316146088")
    )
    kb.row(
        InlineKeyboardButton(text="Модерация", callback_data="admin_moderation", icon_custom_emoji_id="5348568648254529148")
    )
    kb.row(InlineKeyboardButton(text="Закрыть", callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

    text = (
        f'<h1>{EMOJI["stats"]} Админ-панель</h1><br>'
        f'<blockquote>{EMOJI["info"]} Выберите раздел</blockquote>'
    )
    # Send new message and save its ID for future edits
    sent_msg = await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    async with connect_db() as db:
        await db.execute("UPDATE users SET active_msg_id = ? WHERE user_id = ?", (sent_msg.message_id, ADMIN_ID))
        await db.commit()


@dp.message(Command("check"))
async def check_sponsors_data(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(
            "Использование:\n<code>/check USER_ID</code> — данные пользователя\n"
            "<code>/check URL</code> — статистика по спонсору (OWN или PiarFlow)",
            parse_mode="HTML"
        )
        return
    raw = args[1].strip()
    # Ссылка/спонсор: http, t.me, @username, +инвайт или chat_id канала (-100...)
    if (raw.lower().startswith(("http", "t.me", "@", "+"))
            or (raw.startswith("-100") and raw[1:].isdigit())):
        await check_sponsor_link(message, raw)
        return
    try:
        user_id = int(raw)
    except:
        await message.answer("Некорректный ID или ссылка.")
        return

    async with connect_db() as db:
        cur = await db.execute("""
            SELECT username, balance, free_throws, default_throws, premium_throws,
                   nft_throws, nft_premium_throws, games_played,
                   sponsors_total, sponsors_active, sponsors_completed,
                   sponsors_unsubscribed, sponsors_returned, unsubscribed_links,
                   referals, ref_free_throws, total_replenishment, withdrawal, total_gifts_cost
            FROM users WHERE user_id = ?
        """, (user_id,))
        row = await cur.fetchone()
    if not row:
        await message.answer("Пользователь не найден.")
        return
    (username, balance, free_throws, default_throws, premium_throws,
     nft_throws, nft_premium_throws, games_played,
     sp_total, sp_active, sp_completed, sp_unsub, sp_returned, unsub_json,
     refs, ref_free_throws, repl, wdr, gifts) = row

    # Считаем реальное количество заработанных звезд с рефералов
    earn = await count_earned_stars(user_id)

    total_throws = (free_throws or 0) + (default_throws or 0) + (premium_throws or 0) + (nft_throws or 0) + (
                nft_premium_throws or 0)

    text = (
        f"<b>{EMOJI['user']} Информация о пользователе</b>\n\n"
        f"<b>ID:</b> <code>{user_id}</code>\n"
        f"<b>Username:</b> @{username or 'отсутствует'}\n\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"<b>{EMOJI['balance']} Баланс — {balance or 0} {EMOJI['stars']}</b>\n\n"
        f"<b>{EMOJI['serdce1']} Броски</b>\n"
        f"├ Бесплатных: {free_throws or 0}\n"
        f"├ Обычных: {default_throws or 0}\n"
        f"├ Premium: {premium_throws or 0}\n"
        f"├ NFT: {nft_throws or 0}\n"
        f"├ NFT Premium: {nft_premium_throws or 0}\n"
        f"├ Игр сыграно: {games_played or 0}\n"
        f"└ Всего прокрутов: {total_throws}\n\n"
        f"<b>{EMOJI['referals']} Рефералы</b>\n"
        f"├ Приглашено: {refs or 0}\n"
        f"├ Заработано с реф-ов: {earn} {EMOJI['stars']}\n"
        f"└ Заработано бесплатных игр: {ref_free_throws or 0} {EMOJI['serdce']}\n\n"
        f"<b>{EMOJI['deposit']} Финансы</b>\n"
        f"├ Пополнения: {repl or 0}\n"
        f"├ Выводы: {wdr or 0}\n"
        f"└ Выигрыши: {gifts or 0}\n\n"
        f"{await format_subscription_stats_block(bot, user_id)}"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=create_close_keyboard())


# ========== ADMIN CALLBACKS (krug-style) ==========

# Helper for delta formatting
def d(val: int) -> str:
    s = str(val)
    return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""


async def get_delta(key: str, days: int = 1) -> tuple[int, int]:
    """Get delta for a metric over specified days."""
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT value FROM daily_snapshots 
            WHERE metric = ? AND date >= date('now', ? || ' days')
            ORDER BY date ASC LIMIT 1
        """, (key, f"-{days}"))
        row = await cursor.fetchone()
        if not row:
            return 0, 0
        old_val = row[0] or 0
    # Current value
    async with connect_db() as db:
        cursor = await db.execute("SELECT value FROM daily_snapshots WHERE metric = ? ORDER BY date DESC LIMIT 1", (key,))
        row = await cursor.fetchone()
        cur_val = row[0] if row else 0
    return (cur_val - old_val) if cur_val and old_val else 0, cur_val


async def daily_snapshots_worker():
    """Background worker to snapshot daily metrics for delta calculations."""
    import asyncio
    while True:
        try:
            async with connect_db() as db:
                # User metrics
                cur = await db.execute("SELECT COUNT(*) FROM users")
                total_users = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('total_users', ?, date('now'))", (total_users,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE datetime(registration_date) >= datetime('now','-1 day')")
                new_day = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('new_day', ?, date('now'))", (new_day,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE referrer_id IS NOT NULL")
                with_ref = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('with_ref', ?, date('now'))", (with_ref,))

                cur = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE (type='piarflow' AND action='completed') OR (type='own' AND action IN ('subscribed', 'issued'))")
                users_with_tasks = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('users_with_tasks', ?, date('now'))", (users_with_tasks,))

                cur = await db.execute("SELECT COALESCE(SUM(total_replenishment),0) FROM users")
                replenishment = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('replenishment', ?, date('now'))", (replenishment,))

                cur = await db.execute("SELECT COALESCE(SUM(withdrawal),0) FROM users")
                withdrawal = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('withdrawal', ?, date('now'))", (withdrawal,))

                cur = await db.execute("SELECT COALESCE(SUM(total_gifts_cost),0) FROM users")
                gifts_cost = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('gifts_cost', ?, date('now'))", (gifts_cost,))

                cur = await db.execute("SELECT COALESCE(SUM(stars), 0) FROM top_rewards_log")
                top_rewards = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('top_rewards', ?, date('now'))", (top_rewards,))

                cur = await db.execute("SELECT COALESCE(SUM(default_throws),0) FROM users")
                default_throws = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('default_throws', ?, date('now'))", (default_throws,))

                cur = await db.execute("SELECT COALESCE(SUM(premium_throws),0) FROM users")
                premium_throws = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('premium_throws', ?, date('now'))", (premium_throws,))

                cur = await db.execute("SELECT COALESCE(SUM(free_throws),0) FROM users")
                free_throws = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('free_throws', ?, date('now'))", (free_throws,))

                cur = await db.execute("SELECT COALESCE(SUM(nft_throws),0) FROM users")
                nft_throws = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('nft_throws', ?, date('now'))", (nft_throws,))

                cur = await db.execute("SELECT COALESCE(SUM(nft_premium_throws),0) FROM users")
                nft_premium_throws = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('nft_premium_throws', ?, date('now'))", (nft_premium_throws,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_active = 1")
                profile_active = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('profile_active', ?, date('now'))", (profile_active,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE last_profile_bonus > 0")
                profile_received = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('profile_received', ?, date('now'))", (profile_received,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_was_removed = 1")
                profile_removed = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('profile_removed', ?, date('now'))", (profile_removed,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_returned = 1")
                profile_returned = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('profile_returned', ?, date('now'))", (profile_returned,))

                cur = await db.execute("SELECT COUNT(*) FROM used_promo_codes")
                promo_activations = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('promo_activations', ?, date('now'))", (promo_activations,))

                cur = await db.execute("SELECT COUNT(DISTINCT user_id) FROM used_promo_codes")
                promo_users = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('promo_users', ?, date('now'))", (promo_users,))

                cur = await db.execute("SELECT COALESCE(SUM(promo_stars),0) FROM users")
                promo_stars = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('promo_stars', ?, date('now'))", (promo_stars,))

                cur = await db.execute("SELECT COALESCE(SUM(promo_free_throws),0) FROM users")
                promo_free = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('promo_free', ?, date('now'))", (promo_free,))

                # PiarFlow subscription metrics
                cur = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action IN ('subscribed','not_counted')")
                pf_total = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_total', ?, date('now'))", (pf_total,))

                cur = await db.execute("SELECT COALESCE(SUM(sponsors_active),0) FROM users")
                pf_active = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_active', ?, date('now'))", (pf_active,))

                cur = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='completed'")
                pf_completed = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_completed', ?, date('now'))", (pf_completed,))

                cur = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='not_counted'")
                pf_not_counted = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_not_counted', ?, date('now'))", (pf_not_counted,))

                cur = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='unsubscribed'")
                pf_unsub = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_unsub', ?, date('now'))", (pf_unsub,))

                cur = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='returned'")
                pf_returned = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_returned', ?, date('now'))", (pf_returned,))

                cur = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='unsubscribed_free'")
                pf_unsub_free = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_unsub_free', ?, date('now'))", (pf_unsub_free,))

                # OWN metrics: total = all subscriptions ever issued (subscribed + issued), no "completed" concept for OWN
                cur = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action IN ('subscribed','issued')")
                own_total = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('own_total', ?, date('now'))", (own_total,))

                cur = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='issued'")
                own_views = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('own_views_issued', ?, date('now'))", (own_views,))

                cur = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE type='own' AND action IN ('subscribed','issued','completed')")
                own_unique = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('own_unique', ?, date('now'))", (own_unique,))

                cur = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='unsubscribed'")
                own_unsub = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('own_unsub', ?, date('now'))", (own_unsub,))

                await db.commit()
        except Exception as e:
            print(f"Daily snapshots error: {e}")
        await asyncio.sleep(3600)  # Every hour


# Health indicators
async def get_health_indicator(metric: str, value: float) -> str:
    if metric == "referral_conversion":
        if value >= 15: return "🟢"
        elif value >= 5: return "🟡"
        return "🔴"
    if metric == "pending_moderation":
        if value == 0: return "🟢"
        elif value <= 10: return "🟡"
        return "🔴"
    return "⚪"


# Build pre-formatted tables (monospace, perfect alignment in Telegram)
_ADMIN_TITLE_EMOJI = {
    "\U0001f465": "user", "\U0001f4b0": "profit", "\U0001f3ae": "game",
    "\U0001f381": "podarok", "\U0001f39f": "bonus", "\U0001f4cb": "tasks",
    "\U0001f310": "link", "\U0001f4ca": "stats", "\U0001f4c8": "strelka",
    "\U0001f3c6": "trophy", "\U0001f4b3": "deposit", "\U0001f4b8": "withdraw",
    "\U0001f517": "referals", "\u26cf": "miner", "\U0001f525": "fire",
    "\u2b50": "stars", "\U0001f48e": "bonus", "\u2699\ufe0f": "info",
    "\u2699": "info", "\U0001f4bc": "wallet", "\U0001f4dd": "tasks",
    "\U0001f9e9": "dengi", "\U0001f3b5": "game", "\u26a1": "samolet",
    "\U0001f680": "samolet", "\U0001f451": "miner", "\u2620\ufe0f": "x",
}


def _admin_title(title: str) -> str:
    for emo, key in _ADMIN_TITLE_EMOJI.items():
        if emo in title:
            return title.replace(emo, EMOJI.get(key, emo), 1)
    return title


def d(delta: int) -> str:
    """Format delta indicator: +N, -N, or empty."""
    if delta > 0:
        return f"+{delta}"
    if delta < 0:
        return str(delta)
    return ""


def fmt_row(label: str, value: str, delta: str = "") -> str:
    return _adm_row(label, value, delta)
def fmt_header(title: str, delta: str = "") -> str:
    return f"<b>{_admin_title(title)}{_adm_d(delta)}</b><br>" if title else ""
def fmt_section(title: str, delta: str, rows: list) -> str:
    return _adm_sec(title, delta, rows)
@dp.callback_query(F.data == "admin_stats_menu")
async def admin_stats_menu_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Статистика", callback_data="admin_overview", icon_custom_emoji_id="5258330865674494479"),
        InlineKeyboardButton(text="Пользователи", callback_data="admin_users_stats", icon_custom_emoji_id="5348085180965888383")
    )
    kb.row(
        InlineKeyboardButton(text="Контент", callback_data="admin_content", icon_custom_emoji_id="5258508428212445001"),
        InlineKeyboardButton(text="Рефералка", callback_data="admin_refs", icon_custom_emoji_id="5345899231590789685")
    )
    kb.row(
        InlineKeyboardButton(text="Бонус", callback_data="admin_bonus", icon_custom_emoji_id="5278467510604160626"),
        InlineKeyboardButton(text="Спонсоры", callback_data="admin_sponsors", icon_custom_emoji_id="5346047231868842344")
    )
    kb.row(
        InlineKeyboardButton(text="Финансы", callback_data="admin_finance", icon_custom_emoji_id="5260221883940347555"),
        InlineKeyboardButton(text="Топы", callback_data="admin_tops", icon_custom_emoji_id="5348375383316146088")
    )
    kb.row(
        InlineKeyboardButton(text="Модерация", callback_data="admin_moderation", icon_custom_emoji_id="5348568648254529148")
    )
    kb.row(InlineKeyboardButton(text="Закрыть", callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))
    
    text = (
        f'<h1>{EMOJI["stats"]} Админ-панель</h1><br>'
        f'<blockquote>{EMOJI["info"]} Выберите раздел</blockquote>'
    )
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "close_message")
async def close_message_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    try:
        await callback_query.message.delete()
    except:
        pass
    await callback_query.answer()


@dp.callback_query(F.data == "admin_overview")
async def admin_overview_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    # Answer immediately to prevent "query too old" error
    await callback_query.answer()
    
    # Get all metrics with deltas
    total_users_delta, _ = await get_delta("total_users", 1)
    new_day_delta, _ = await get_delta("new_day", 1)
    with_ref_delta, _ = await get_delta("with_ref", 1)
    users_with_tasks_delta, _ = await get_delta("users_with_tasks", 1)
    replenishment_delta, _ = await get_delta("replenishment", 1)
    withdrawal_delta, _ = await get_delta("withdrawal", 1)
    gifts_cost_delta, _ = await get_delta("gifts_cost", 1)
    top_rewards_delta, _ = await get_delta("top_rewards", 1)
    default_throws_delta, _ = await get_delta("default_throws", 1)
    premium_throws_delta, _ = await get_delta("premium_throws", 1)
    free_throws_delta, _ = await get_delta("free_throws", 1)
    nft_throws_delta, _ = await get_delta("nft_throws", 1)
    nft_premium_throws_delta, _ = await get_delta("nft_premium_throws", 1)
    profile_active_delta, _ = await get_delta("profile_active", 1)
    profile_received_delta, _ = await get_delta("profile_received", 1)
    profile_removed_delta, _ = await get_delta("profile_removed", 1)
    profile_returned_delta, _ = await get_delta("profile_returned", 1)
    promo_activations_delta, _ = await get_delta("promo_activations", 1)
    promo_users_delta, _ = await get_delta("promo_users", 1)
    promo_stars_delta, _ = await get_delta("promo_stars", 1)
    promo_free_delta, _ = await get_delta("promo_free", 1)
    pf_total_delta, _ = await get_delta("pf_total", 1)
    pf_active_delta, _ = await get_delta("pf_active", 1)
    pf_completed_delta, _ = await get_delta("pf_completed", 1)
    pf_not_counted_delta, _ = await get_delta("pf_not_counted", 1)
    pf_unsub_delta, _ = await get_delta("pf_unsub", 1)
    pf_returned_delta, _ = await get_delta("pf_returned", 1)
    pf_unsub_free_delta, _ = await get_delta("pf_unsub_free", 1)
    own_total_delta, _ = await get_delta("own_total", 1)
    own_views_issued_delta, _ = await get_delta("own_views_issued", 1)
    own_unique_delta, _ = await get_delta("own_unique", 1)
    own_unsub_delta, _ = await get_delta("own_unsub", 1)
    
    # Current values
    async with connect_db() as db:
        cursor = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE datetime(registration_date) >= datetime('now','-1 day')")
        new_day = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE datetime(registration_date) >= datetime('now','-30 day')")
        new_month = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE referrer_id IS NOT NULL")
        with_ref = (await cursor.fetchone())[0] or 0
        
        without_ref = total_users - with_ref

        cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE (type='piarflow' AND action='completed') OR (type='own' AND action IN ('subscribed', 'issued'))")
        users_with_tasks = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE referrer_id IS NOT NULL")
        total_referrals = (await cursor.fetchone())[0] or 0
        
        ref_percent = round(with_ref / total_users * 100, 1) if total_users else 0
        
        # Finances
        cursor = await db.execute("SELECT COALESCE(SUM(total_replenishment),0) FROM users")
        replenishment = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(withdrawal),0) FROM users")
        withdrawal = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(total_gifts_cost),0) FROM users")
        gifts_cost = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(stars), 0) FROM top_rewards_log")
        top_rewards = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) * 2 FROM users WHERE referrer_id IS NOT NULL AND opening >= 10")
        ref_rewards = (await cursor.fetchone())[0] or 0
        
        # Throws
        cursor = await db.execute("SELECT COALESCE(SUM(default_throws),0) FROM users")
        default_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(premium_throws),0) FROM users")
        premium_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(free_throws),0) FROM users")
        free_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(nft_throws),0) FROM users")
        nft_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(nft_premium_throws),0) FROM users")
        nft_premium_throws = (await cursor.fetchone())[0] or 0
        
        total_throws = free_throws + default_throws + premium_throws + nft_throws + nft_premium_throws
        
        profit = default_throws * 1 + premium_throws * 2 + nft_throws * 5 + nft_premium_throws * 10
        
        net_profit = replenishment - withdrawal
        cursor = await db.execute("SELECT COALESCE(SUM(promo_stars),0) FROM users")
        promo_stars_sum = (await cursor.fetchone())[0] or 0
        total_earnings = gifts_cost + promo_stars_sum + top_rewards + ref_rewards
        
        # Profile bonus
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_active = 1")
        profile_active = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE last_profile_bonus > 0")
        profile_received = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_was_removed = 1")
        profile_removed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_returned = 1")
        profile_returned = (await cursor.fetchone())[0] or 0
        
        # Promo codes
        cursor = await db.execute("SELECT COUNT(*) FROM used_promo_codes")
        promo_activations = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM used_promo_codes")
        promo_users = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(promo_stars),0) FROM users")
        promo_stars = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(promo_free_throws),0) FROM users")
        promo_free = (await cursor.fetchone())[0] or 0
        
        # Спонсоры: единый слой метрик sponsors_core.stats
        pfm = await piarflow_metrics(sponsor_integration)
        lm = await local_metrics(db)
        om = await own_core.own_metrics("hearts")
        own_total, own_views_issued, own_unique = om["subs"], lm["own_issued"], om["unique"]
        pf_sold_subs, pf_completed = pfm["sold_subs"], pfm["counted"]
        pf_views_issued, pf_unique = lm["pf_issued"], lm["pf_unique"]
        pf_earned, pf_available = pfm["earned"], pfm["available"]
        piarflow_bot = {"earned": pfm["earned"]}

        cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='piarflow' AND action IN ('subscribed', 'issued') AND date(created_at) = date('now')")
        pf_subs_24h = (await cursor.fetchone())[0] or 0
    
    # Health indicators
    referral_conversion = (total_referrals / with_ref * 100) if with_ref > 0 else 0
    ref_health = await get_health_indicator("referral_conversion", referral_conversion)
    
    # Build sections
    sec_users = fmt_section('👥 Пользователи', str(total_users_delta), [
        fmt_row('Всего', f'{total_users:,}', str(total_users_delta)),
        fmt_row('За 24ч', f'{new_day:,}', str(new_day_delta)),
        fmt_row('За 30 дн', f'{new_month:,}'),
        fmt_row('По рефке', f'{with_ref:,}', str(with_ref_delta)),
        fmt_row('Без рефки', f'{without_ref:,}'),
        fmt_row('Конверсия', f'{ref_percent}%'),
        fmt_row('Выполнили задание', f'{users_with_tasks:,}', str(users_with_tasks_delta)),
        fmt_row('Всего рефералов', f'{total_referrals:,}'),
    ])
    
# Add sponsor earnings (all services)
    _earned_map = await sponsors_earned(sponsor_integration, "hearts")
    sponsor_earned = sum(_earned_map.values())

    # Calculate owner's profit: deposits + sponsor earnings - withdrawals
    profit_all = replenishment + sponsor_earned - withdrawal

    sec_finance = fmt_section('💰 Финансы', '', [
        fmt_row('Пополнения', f'{replenishment:,} {EMOJI["stars"]}'),
        fmt_row('Заработано', f'{sponsor_earned:,.2f}₽'),
        fmt_row('Выведено', f'{withdrawal:,} {EMOJI["stars"]}', str(withdrawal_delta)),
        fmt_row('Чистая прибыль', f'{profit_all:,.2f}₽'),
    ])
    
    sec_throws = fmt_section('🎮 АКТИВНОСТЬ БРОСКОВ', str(default_throws_delta + premium_throws_delta + free_throws_delta + nft_throws_delta + nft_premium_throws_delta), [
        fmt_row('Бесплатных', f'{free_throws:,}', str(free_throws_delta)),
        fmt_row('Обычных', f'{default_throws:,}', str(default_throws_delta)),
        fmt_row('Premium', f'{premium_throws:,}', str(premium_throws_delta)),
        fmt_row('NFT', f'{nft_throws:,}', str(nft_throws_delta)),
        fmt_row('NFT Premium', f'{nft_premium_throws:,}', str(nft_premium_throws_delta)),
    ])
    
    sec_profile = fmt_section('🎁 ПРИПИСКА', str(profile_active_delta + profile_received_delta + profile_removed_delta + profile_returned_delta), [
        fmt_row('Активно', f'{profile_active:,}', str(profile_active_delta)),
        fmt_row('Получили', f'{profile_received:,}', str(profile_received_delta)),
        fmt_row('Сняли', f'{profile_removed:,}', str(profile_removed_delta)),
        fmt_row('Вернули', f'{profile_returned:,}', str(profile_returned_delta)),
    ])
    
    sec_promo = fmt_section('🎟 ПРОМОКОДЫ', str(promo_activations_delta + promo_users_delta), [
        fmt_row('Активаций', f'{promo_activations:,}', str(promo_activations_delta)),
        fmt_row('Людей', f'{promo_users:,}', str(promo_users_delta)),
        fmt_row('Stars', f'{promo_stars:,} {EMOJI["stars"]}', str(promo_stars_delta)),
        fmt_row('Попыток', f'{promo_free:,}', str(promo_free_delta)),
    ])
    
    # OWN + PIARFLOW sponsor summary (same format as admin_sponsors)
    own_total_delta, _ = await get_delta("own_total", 1)
    pf_subs_total_delta, _ = await get_delta("pf_subs_completed", 1)
    
    sec_own = fmt_section('📋 Обязательные подписки', str(own_total_delta), [
        fmt_row('Подписок', f'{own_total:,}'),
        fmt_row('Выдано спонсоров', f'{own_views_issued:,}'),
        fmt_row('Уникальных юзеров', f'{own_unique:,}'),
    ])

    pool = await pool_metrics("hearts")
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
    sec_pf = fmt_section('🌐 Спонсоры', str(pf_subs_total_delta), [
        fmt_row('Подписок', f'{_subs_all:,}'),
        fmt_row('Выдано спонсоров', f'{_pm["issued"]:,}'),
        fmt_row('Уникальных юзеров', f'{_pm["unique_users"]:,}'),
        fmt_row('Заработано', f'{_earned_all:,.2f}₽'),
    ])
    
    text = (
        f'<h1>{EMOJI["stats"]} Статистика проекта</h1><br>'
        f'<blockquote>{EMOJI["info"]} Реф: {ref_health}</blockquote><br>\n'
        f"{sec_users}\n\n"
        f"{sec_finance}\n\n"
        f"{sec_throws}\n\n"
        f"{sec_profile}\n\n"
        f"{sec_promo}\n\n"
        f"{sec_own}\n\n"
        f"{sec_pf}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_overview", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


async def edit_active_message(message: Message, text: str, kb=None, parse_mode='HTML', disable_web_page_preview=False):
    """Edit message in place, handling photo -> text transitions."""
    reply_markup = kb.as_markup() if hasattr(kb, 'as_markup') else kb
    rich = "<table" in (text or "")

    try:
        if message.photo:
            try:
                await message.delete()
            except:
                pass
            if rich:
                sent = await bot.send_rich_message(message.chat.id, InputRichMessage(html=text), reply_markup=reply_markup)
            else:
                sent = await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode,
                                            disable_web_page_preview=disable_web_page_preview)
            async with connect_db() as db:
                await db.execute(
                    "UPDATE users SET active_msg_id = ? WHERE user_id = ?",
                    (sent.message_id, ADMIN_ID)
                )
                await db.commit()
            return
        
        if rich:
            await message.edit_text(rich_message=InputRichMessage(html=text), reply_markup=reply_markup,
                                    disable_web_page_preview=disable_web_page_preview)
        else:
            await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode,
                                   disable_web_page_preview=disable_web_page_preview)
    except Exception as e:
        if "message is not modified" not in str(e):
            try:
                await message.delete()
            except:
                pass
            if rich:
                sent = await bot.send_rich_message(message.chat.id, InputRichMessage(html=text), reply_markup=reply_markup)
            else:
                sent = await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode,
                                            disable_web_page_preview=disable_web_page_preview)
            async with connect_db() as db:
                await db.execute(
                    "UPDATE users SET active_msg_id = ? WHERE user_id = ?",
                    (sent.message_id, ADMIN_ID)
                )
                await db.commit()
    
    # Update DB on success
    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET active_msg_id = ? WHERE user_id = ?",
            (message.message_id, ADMIN_ID)
        )
        await db.commit()


@dp.callback_query(F.data == "admin_users_stats")
async def admin_users_stats_callback(callback_query: CallbackQuery):
    """General user statistics (not search) - like miner.py admin_users"""
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        cursor = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE datetime(registration_date) >= datetime('now','-1 day')")
        new_day = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE datetime(registration_date) >= datetime('now','-30 day')")
        new_month = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE referrer_id IS NOT NULL")
        with_ref = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(referals),0) FROM users")
        total_refs = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE (type='piarflow' AND action='completed') OR (type='own' AND action IN ('subscribed', 'issued'))")
        users_with_tasks = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COALESCE(SUM(balance),0) FROM users")
        total_balance = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(total_replenishment),0) FROM users")
        total_replenishment = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(withdrawal),0) FROM users")
        total_withdrawal = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(total_gifts_cost),0) FROM users")
        total_gifts = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE games_played > 0")
        active_players = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_active = 1")
        profile_active = (await cursor.fetchone())[0] or 0
    
    ref_percent = round(with_ref / total_users * 100, 1) if total_users else 0
    
    sec_users = fmt_section('👥 ПОЛЬЗОВАТЕЛИ', '', [
        fmt_row('Всего пользователей', f'{total_users:,}'),
        fmt_row('За 24ч', f'{new_day:,}'),
        fmt_row('За 30 дн', f'{new_month:,}'),
        fmt_row('По рефке', f'{with_ref:,} ({ref_percent}%)'),
        fmt_row('Выполнили задание', f'{users_with_tasks:,}'),
        fmt_row('Всего рефералов', f'{total_refs:,}'),
    ])
    sec_finance = fmt_section('💰 ФИНАНСЫ', '', [
        fmt_row('Общий баланс', f'{total_balance:,} {EMOJI["stars"]}'),
        fmt_row('Пополнения', f'{total_replenishment:,} {EMOJI["stars"]}'),
        fmt_row('Выводы', f'{total_withdrawal:,} {EMOJI["stars"]}'),
        fmt_row('Выигрыши', f'{total_gifts:,} {EMOJI["stars"]}'),
    ])
    sec_games = fmt_section('🎮 ИГРЫ', '', [
        fmt_row('Играли хоть раз', f'{active_players:,}'),
    ])
    sec_profile = fmt_section('🎁 ПРИПИСКА', '', [
        fmt_row('Приписка активно', f'{profile_active:,}'),
    ])

    text = f"<b>{EMOJI['user']} Пользователи</b>\n\n{sec_users}\n\n{sec_finance}\n\n{sec_games}\n\n{sec_profile}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_users")
async def admin_users_callback(callback_query: CallbackQuery, state: FSMContext):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    await state.set_state(AdminStates.check_user)
    await state.update_data(admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message,
        f"<b>{EMOJI['user']} Проверка пользователя</b>\n\n"
        "Пришлите ID пользователя для просмотра подробной статистики.",
        kb, parse_mode='HTML')


@dp.message(AdminStates.check_user)
async def process_check_user(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    try:
        await message.delete()
    except:
        pass
    
    try:
        target_id = int(message.text.strip())
    except ValueError:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
        await edit_active_message(message, "<b>Неверный ID</b>", kb, parse_mode='HTML')
        return
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT username, balance, free_throws, default_throws, premium_throws,
                   nft_throws, nft_premium_throws, games_played,
                   sponsors_total, sponsors_active, sponsors_completed,
                   sponsors_unsubscribed, sponsors_returned, unsubscribed_links,
                   referals, ref_free_throws, total_replenishment, withdrawal, total_gifts_cost
            FROM users WHERE user_id = ?
        """, (target_id,))
        row = await cursor.fetchone()
    if not row:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
        await edit_active_message(message, "<b>Пользователь не найден</b>", kb, parse_mode='HTML')
        return
    
    (username, balance, free_throws, default_throws, premium_throws,
     nft_throws, nft_premium_throws, games_played,
     sp_total, sp_active, sp_completed, sp_unsub, sp_returned, unsub_json,
     refs, ref_free_throws, repl, wdr, gifts) = row
    
    earn = await count_earned_stars(target_id)
    total_throws = (free_throws or 0) + (default_throws or 0) + (premium_throws or 0) + (nft_throws or 0) + (nft_premium_throws or 0)
    
    text = (
        f"<b>{EMOJI['user']} Информация о пользователе</b>\n\n"
        f"<b>ID:</b> <code>{target_id}</code>\n"
        f"<b>Username:</b> @{username or 'отсутствует'}\n\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"<b>{EMOJI['balance']} Баланс — {balance or 0} {EMOJI['stars']}</b>\n\n"
        f"<b>{EMOJI['serdce1']} Броски</b>\n"
        f"├ Бесплатных: {free_throws or 0}\n"
        f"├ Обычных: {default_throws or 0}\n"
        f"├ Premium: {premium_throws or 0}\n"
        f"├ NFT: {nft_throws or 0}\n"
        f"├ NFT Premium: {nft_premium_throws or 0}\n"
        f"├ Игр сыграно: {games_played or 0}\n"
        f"└ Всего прокрутов: {total_throws}\n\n"
        f"<b>{EMOJI['referals']} Рефералы</b>\n"
        f"├ Приглашено: {refs or 0}\n"
        f"├ Заработано с реф-ов: {earn} {EMOJI['stars']}\n"
        f"└ Заработано бесплатных игр: {ref_free_throws or 0} {EMOJI['serdce']}\n\n"
        f"<b>{EMOJI['deposit']} Финансы</b>\n"
        f"├ Пополнения: {repl or 0}\n"
        f"├ Выводы: {wdr or 0}\n"
        f"└ Выигрыши: {gifts or 0}\n\n"
        f"{await format_subscription_stats_block(message.bot, target_id)}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data=f"admin_check_{target_id}", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(message, text, kb, parse_mode='HTML', disable_web_page_preview=True)


@dp.callback_query(F.data.startswith("admin_check_"))
async def admin_check_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    target_id = int(callback_query.data.split("_")[-1])
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT username, balance, free_throws, default_throws, premium_throws,
                   nft_throws, nft_premium_throws, games_played,
                   sponsors_total, sponsors_active, sponsors_completed,
                   sponsors_unsubscribed, sponsors_returned, unsubscribed_links,
                   referals, ref_free_throws, total_replenishment, withdrawal, total_gifts_cost
            FROM users WHERE user_id = ?
        """, (target_id,))
        row = await cursor.fetchone()
    if not row:
        await callback_query.answer("Пользователь не найден", show_alert=True)
        return
    
    (username, balance, free_throws, default_throws, premium_throws,
     nft_throws, nft_premium_throws, games_played,
     sp_total, sp_active, sp_completed, sp_unsub, sp_returned, unsub_json,
     refs, ref_free_throws, repl, wdr, gifts) = row
    
    earn = await count_earned_stars(target_id)
    total_throws = (free_throws or 0) + (default_throws or 0) + (premium_throws or 0) + (nft_throws or 0) + (nft_premium_throws or 0)
    
    text = (
        f"<b>{EMOJI['user']} Информация о пользователе</b>\n\n"
        f"<b>ID:</b> <code>{target_id}</code>\n"
        f"<b>Username:</b> @{username or 'отсутствует'}\n\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"<b>{EMOJI['balance']} Баланс — {balance or 0} {EMOJI['stars']}</b>\n\n"
        f"<b>{EMOJI['serdce1']} Броски</b>\n"
        f"├ Бесплатных: {free_throws or 0}\n"
        f"├ Обычных: {default_throws or 0}\n"
        f"├ Premium: {premium_throws or 0}\n"
        f"├ NFT: {nft_throws or 0}\n"
        f"├ NFT Premium: {nft_premium_throws or 0}\n"
        f"├ Игр сыграно: {games_played or 0}\n"
        f"└ Всего прокрутов: {total_throws}\n\n"
        f"<b>{EMOJI['referals']} Рефералы</b>\n"
        f"├ Приглашено: {refs or 0}\n"
        f"├ Заработано с реф-ов: {earn} {EMOJI['stars']}\n"
        f"└ Заработано бесплатных игр: {ref_free_throws or 0} {EMOJI['serdce']}\n\n"
        f"<b>{EMOJI['deposit']} Финансы</b>\n"
        f"├ Пополнения: {repl or 0}\n"
        f"├ Выводы: {wdr or 0}\n"
        f"└ Выигрыши: {gifts or 0}\n\n"
        f"{await format_subscription_stats_block(callback_query.bot, target_id)}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data=f"admin_check_{target_id}", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML', disable_web_page_preview=True)
    await callback_query.answer()


@dp.callback_query(F.data == "admin_content")
async def admin_content_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    # Get deltas
    total_gifts_delta, _ = await get_delta("gifts_cost", 1)
    total_top_rewards_delta, _ = await get_delta("top_rewards", 1)
    
    async with connect_db() as db:
        cursor = await db.execute("SELECT COUNT(*) FROM gift_wins")
        total_gifts = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(amount),0) FROM gift_wins")
        total_gifts_stars = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(stars),0) FROM top_rewards_log")
        top_rewards_total = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM top_rewards_log")
        top_rewards_count = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(default_throws),0) FROM users")
        default_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(premium_throws),0) FROM users")
        premium_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(free_throws),0) FROM users")
        free_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(nft_throws),0) FROM users")
        nft_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(nft_premium_throws),0) FROM users")
        nft_premium_throws = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(games_played),0) FROM users")
        total_games = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COUNT(*) FROM promo_codes WHERE activations > 0")
        active_promos = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COUNT(*) FROM used_promo_codes")
        promo_uses = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COALESCE(SUM(pc.amount),0) FROM used_promo_codes upc JOIN promo_codes pc ON pc.code = upc.code WHERE pc.type = 'stars'")
        promo_stars_issued = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COALESCE(SUM(pc.amount),0) FROM used_promo_codes upc JOIN promo_codes pc ON pc.code = upc.code WHERE pc.type = 'throws'")
        promo_throws_issued = (await cursor.fetchone())[0] or 0
    total_throws = free_throws + default_throws + premium_throws + nft_throws + nft_premium_throws
    
    sec_throws = fmt_section('🎮 АКТИВНОСТЬ БРОСКОВ', str(total_gifts_delta + total_top_rewards_delta), [
        fmt_row('Бесплатных', f'{free_throws:,}'),
        fmt_row('Обычных', f'{default_throws:,}'),
        fmt_row('Premium', f'{premium_throws:,}'),
        fmt_row('NFT', f'{nft_throws:,}'),
        fmt_row('NFT Premium', f'{nft_premium_throws:,}'),
        fmt_row('Игр всего', f'{total_games:,}'),
    ])

    sec_gifts = fmt_section('🎁 ВЫИГРЫШИ', str(total_gifts_delta), [
        fmt_row('Всего выигрышей', f'{total_gifts:,}'),
        fmt_row('Stars выигрышами', f'{total_gifts_stars:,} {EMOJI["stars"]}'),
    ])
    
    sec_top = fmt_section('🏆 ТОП НАГРАДЫ', str(total_top_rewards_delta), [
        fmt_row('Всего наград', f'{top_rewards_count:,}'),
        fmt_row('Stars наград', f'{top_rewards_total:,} {EMOJI["stars"]}'),
    ])

    sec_promo = fmt_section('🎟 ПРОМОКОДЫ', '', [
        fmt_row('Активных', f'{active_promos:,}'),
        fmt_row('Использований', f'{promo_uses:,}'),
        fmt_row('Выдано звезд', f'{promo_stars_issued:,} {EMOJI["stars"]}'),
        fmt_row('Выдано попыток', f'{promo_throws_issued:,}'),
    ])

    text = (
        f"<b>{EMOJI['stats']} Контент</b>\n\n"
        f"{sec_throws}\n\n"
        f"{sec_gifts}\n\n"
        f"{sec_top}\n\n"
        f"{sec_promo}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_content", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await callback_query.answer()
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_refs")
async def admin_refs_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    total_invited_delta, _ = await get_delta("with_ref", 1)
    
    async with connect_db() as db:
        cursor = await db.execute("SELECT COALESCE(SUM(referals),0) FROM users")
        total_invited = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(completed_count),0) FROM users")
        total_completed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(ref_earned),0) FROM users")
        total_ref_earned = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE referals > 0")
        users_with_refs = (await cursor.fetchone())[0] or 0
        
        # Referral revenue: sum of purchases made by referred users
        cursor = await db.execute("""
            SELECT COALESCE(SUM(u.total_gifts_cost),0) 
            FROM users u
            WHERE u.referrer_id > 0
        """)
        referral_revenue = (await cursor.fetchone())[0] or 0
        
        roi = (referral_revenue / total_invited) if total_invited > 0 else 0
        conversion = (total_completed / total_invited * 100) if total_invited > 0 else 0
        
        # Top 30 referrers by earned - use correct column names
        cursor = await db.execute("""
            SELECT user_id, username, referals, completed_count, ref_earned
            FROM users WHERE referals > 0 ORDER BY ref_earned DESC, referals DESC LIMIT 30
        """)
        top_refs = await cursor.fetchall()
    
    ref_health = await get_health_indicator("referral_conversion", conversion)
    
    sec_stats = fmt_section('📊 Общая статистика', str(total_invited_delta), [
        fmt_row('Приглашено', f'         {total_invited:,}'),
        fmt_row('Выполнили условие', f'         {total_completed:,} ({conversion:.2f}%)'),
        fmt_row('Заработано рефоводами', f'         {total_ref_earned:,} {EMOJI["stars"]}'),
        fmt_row('Рефоводов', f'         {users_with_refs:,}'),
    ])
    
    sec_roi = fmt_section('📈 ROI', '', [
        fmt_row('Выручка', f'         {referral_revenue:,} {EMOJI["stars"]}'),
        fmt_row('ROI/инвайт', f'         {roi:.2f} {EMOJI["stars"]}'),
    ])
    
    top_lines = []
    if top_refs:
        for i, (uid, uname, invited, completed, earned) in enumerate(top_refs, 1):
            name = uname or f"ID{uid}"
            top_lines.append(fmt_row(f'{i}. @{name}', f'{invited}инв {completed}гот {earned:,}{EMOJI["stars"]}'))
    else:
        top_lines.append(fmt_row('Нет данных', ''))
    
    sec_top = fmt_section('🏆 Топ-30 рефоводов', '', top_lines)
    
    text = (
        f"<b>{EMOJI['referals']} Рефералка</b>  {ref_health}\n\n"
        f"{sec_stats}\n\n"
        f"{sec_roi}\n\n"
        f"{sec_top}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_refs", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_finance")
async def admin_finance_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    replenishment_delta, _ = await get_delta("replenishment", 1)
    withdrawal_delta, _ = await get_delta("withdrawal", 1)
    gifts_cost_delta, _ = await get_delta("gifts_cost", 1)
    top_rewards_delta, _ = await get_delta("top_rewards", 1)
    
    async with connect_db() as db:
        cursor = await db.execute("SELECT COALESCE(SUM(total_replenishment),0) FROM users")
        replenishment = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(withdrawal),0) FROM users")
        withdrawal = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(total_gifts_cost),0) FROM users")
        gifts_cost = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(stars), 0) FROM top_rewards_log")
        top_rewards = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) * 2 FROM users WHERE referrer_id IS NOT NULL AND opening >= 10")
        ref_rewards = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(promo_stars),0) FROM users")
        promo_stars = (await cursor.fetchone())[0] or 0
        
    earned_map = await sponsors_earned(sponsor_integration, "hearts")
    sponsor_earned_total = sum(earned_map.values())


    # Owner's profit: deposits + sponsor earnings - withdrawals
    owner_revenue = replenishment + sponsor_earned_total
    owner_expenses = withdrawal
    profit = owner_revenue - owner_expenses

    rev_rows = [fmt_row('Пополнения', f'{replenishment:,} {EMOJI["stars"]}')]
    for svc in ("piarflow", "flyer", "subgram", "mgram", "tgrass", "trafsly", "traffy", "botohub", "linkni"):
        rev_rows.append(fmt_row(svc.upper(), f'{earned_map.get(svc, 0):,.2f} {EMOJI["stars"]}'))
    rev_rows.append(fmt_row('Итого', f'{owner_revenue:,.2f} {EMOJI["stars"]}'))
    sec_revenue = fmt_section('💳 Доход (за все время)', '', rev_rows)

    sec_expenses = fmt_section('💸 Расход', '', [
        fmt_row('Выводы', f'{withdrawal:,} {EMOJI["stars"]}'),
        fmt_row('Итого', f'{owner_expenses:,.2f} {EMOJI["stars"]}'),
    ])

    sec_profit = fmt_section('💰 Прибыль', '', [
        fmt_row('Итого', f'{int(profit):,} {EMOJI["stars"]}'),
    ])

    text = (
        f"<b>{EMOJI['stats']} Финансы</b>\n\n"
        f"{sec_revenue}\n\n"
        f"{sec_expenses}\n\n"
        f"{sec_profit}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_finance", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops")
async def admin_tops_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Игры", callback_data="admin_tops_games", icon_custom_emoji_id="5280769763398671636"),
        InlineKeyboardButton(text="Спонсоры", callback_data="admin_tops_tasks", icon_custom_emoji_id="5280769763398671636")
    )
    kb.row(
        InlineKeyboardButton(text="Рефы", callback_data="admin_tops_refs", icon_custom_emoji_id="5258513401784573443"),
        InlineKeyboardButton(text="Заработок", callback_data="admin_tops_earnings", icon_custom_emoji_id="5280769763398671636")
    )
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    text = f"<b>{EMOJI['stats']} Топы</b>\n\nВыберите категорию:"
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_games")
async def admin_tops_games_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT user_id, username, games_played
            FROM users WHERE games_played > 0 ORDER BY games_played DESC LIMIT 30
        """)
        top_games = await cursor.fetchall()
    
    game_rows = []
    if top_games:
        for i, (uid, uname, games) in enumerate(top_games, 1):
            name = uname or f"ID{uid}"
            game_rows.append(fmt_row(f'{i}. @{name}', f'{games:,}'))
    else:
        game_rows.append(fmt_row('Нет данных', ''))
    
    sec_games = fmt_section(f'🎮 Топ по играм {EMOJI["game"]}', '', game_rows)
    
    text = f"<b>{EMOJI['stats']} Топ-30: Игры</b>\n\n{sec_games}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_tops_games", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_tops_tasks")
async def admin_tops_tasks_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        counts = await sponsor_task_counts_all("hearts", db)
    top_items = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:30]

    names = {}
    if top_items:
        async with connect_db() as db:
            cur = await db.execute(
                f"SELECT user_id, username, first_name FROM users WHERE user_id IN ({','.join('?' * len(top_items))})",
                [uid for uid, _ in top_items])
            for r in await cur.fetchall():
                names[r[0]] = (r[1] or "", r[2] or "")

    task_rows = []
    if top_items:
        for i, (uid, val) in enumerate(top_items, 1):
            uname, fname = names.get(uid, ("", ""))
            name = uname or fname or f"ID{uid}"
            task_rows.append(fmt_row(f'{i}. @{name}', f'{val:,}'))
    else:
        task_rows.append(fmt_row('Нет данных', ''))
    
    sec_tasks = fmt_section(f'🌐 Топ по спонсорам {EMOJI["tasks"]}', '', task_rows)

    text = f"<b>{EMOJI['stats']} Топ-30: Спонсоры</b>\n\n{sec_tasks}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_tops_tasks", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_tops_refs")
async def admin_tops_refs_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT user_id, username, referals, completed_count, ref_earned
            FROM users WHERE referals > 0 ORDER BY ref_earned DESC, referals DESC LIMIT 30
        """)
        top_refs = await cursor.fetchall()
    
    ref_rows = []
    if top_refs:
        for i, (uid, uname, invited, completed, earned) in enumerate(top_refs, 1):
            name = uname or f"ID{uid}"
            ref_rows.append(fmt_row(f'{i}. @{name}', f'{invited}инв {completed}гот {earned:,}{EMOJI["stars"]}'))
    else:
        ref_rows.append(fmt_row('Нет данных', ''))
    
    sec_refs = fmt_section(f'🔗 Топ по рефам {EMOJI["referals"]}', '', ref_rows)
    
    text = f"<b>{EMOJI['stats']} Топ-30: Рефы</b>\n\n{sec_refs}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_tops_refs", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_tops_earnings")
async def admin_tops_earnings_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        # Combined earnings: gifts + promos + top rewards + refs
        cursor = await db.execute("""
            SELECT u.user_id, u.username,
                   u.total_gifts_cost + u.promo_stars
                   + COALESCE((SELECT COUNT(*) * 2 FROM users r WHERE r.referrer_id = u.user_id AND r.opening >= 10), 0)
                   + COALESCE((SELECT COALESCE(SUM(t.stars), 0) FROM top_rewards_log t WHERE t.user_id = u.user_id), 0) AS earned
            FROM users u
            WHERE (u.total_gifts_cost + u.promo_stars) > 0
               OR EXISTS (SELECT 1 FROM users r WHERE r.referrer_id = u.user_id AND r.opening >= 10)
               OR EXISTS (SELECT 1 FROM top_rewards_log t WHERE t.user_id = u.user_id)
        """)
        all_earnings = await cursor.fetchall()
    
    # Filter out bot usernames
    bot_names = {"CryptoKing", "StarLord", "MoonWalker", "NeonFlex", "PixelMaster",
                 "TurboX", "ZigZag", "FrostByte", "ShadowWin", "LuckyCharm",
                 "BlazeIt", "RocketMan", "NinjaStar", "GhostPlay", "DiamondDog"}
    
    earn_rows = []
    filtered = [(r[0], r[1], r[2]) for r in all_earnings if r[1] not in bot_names]
    filtered.sort(key=lambda x: x[2], reverse=True)
    
    for i, (uid, uname, earned) in enumerate(filtered[:30], 1):
        name = uname or f"ID{uid}"
        earn_rows.append(fmt_row(f'{i}. @{name}', f'{earned:,} {EMOJI["stars"]}'))
    
    if not earn_rows:
        earn_rows.append(fmt_row('Нет данных', ''))
    
    sec_earnings = fmt_section(f'💰 Топ по заработку {EMOJI["money1"]}', '', earn_rows)
    
    text = f"<b>{EMOJI['stats']} Топ-30: Заработок</b>\n\n{sec_earnings}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_tops_earnings", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_moderation")
async def admin_moderation_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Проверить юзера", callback_data="admin_users", icon_custom_emoji_id="5258011929993026890"),
        InlineKeyboardButton(text="Рассылка", callback_data="admin_broadcast")
    )
    kb.row(
        InlineKeyboardButton(text="Промокоды", callback_data="admin_promo", icon_custom_emoji_id="5278467510604160626")
    )
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    text = (
        f"<b>🔨 Модерация</b>\n\n"
        f"Выберите инструмент:"
    )
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_callback(callback_query: CallbackQuery, state: FSMContext):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await state.set_state(AdminStates.broadcast)
    await state.update_data(admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message,
        f"<b>📢 Рассылка</b>\n\n"
        "Пришлите текст сообщения для рассылки (поддерживается HTML).\n"
        "Можно прикрепить фото/видео/гифку — они будут отправлены вместе с текстом.",
        kb, parse_mode='HTML')
    await callback_query.answer()


@dp.message(AdminStates.broadcast)
async def process_broadcast(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    if not message.text and not message.caption:
        await message.answer("Текст обязателен для рассылки")
        return
    
    text = message.text or message.caption
    entities = message.entities or message.caption_entities
    
    try:
        await message.delete()
    except:
        pass
    
    async with connect_db() as db:
        cursor = await db.execute("SELECT user_id FROM users")
        user_ids = [row[0] for row in await cursor.fetchall()]
    
    sent = 0
    failed = 0
    
    for user_id in user_ids:
        try:
            if message.photo:
                await message.bot.send_photo(user_id, message.photo[-1].file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.video:
                await message.bot.send_video(user_id, message.video.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.animation:
                await message.bot.send_animation(user_id, message.animation.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.document:
                await message.bot.send_document(user_id, message.document.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.voice:
                await message.bot.send_voice(user_id, message.voice.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.audio:
                await message.bot.send_audio(user_id, message.audio.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            else:
                await message.bot.send_message(user_id, text, entities=entities, parse_mode='HTML')
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)  # Rate limit
    
    result_text = (
        f"<b>✅ Рассылка завершена</b>\n\n"
        f"✅ Отправлено: {sent}\n"
        f"❌ Ошибок: {failed}\n"
        f"👤 Всего пользователей: {sent + failed}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(message, result_text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_promo")
async def admin_promo_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT code, type, amount, max_uses, used_count, 
                   CASE WHEN expires_at > strftime('%s','now') AND used_count < max_uses THEN '✅' ELSE '❌' END as status,
                   datetime(expires_at, 'unixepoch') as expires
            FROM promo_codes ORDER BY created_at DESC LIMIT 50
        """)
        promos = await cursor.fetchall()
    
    promo_rows = []
    if promos:
        for code, ptype, amount, max_uses, used, status, expires in promos:
            type_text = "Stars" if ptype == "stars" else "Попытки"
            promo_rows.append(fmt_row(f'{code} ({type_text} {amount})', f'{used}/{max_uses} {status} до {expires}'))
    else:
        promo_rows.append(fmt_row('Нет промокодов', ''))
    
    sec_promo = fmt_section(f'🎟 Промокоды {EMOJI["podarok1"]}', '', promo_rows)
    
    text = f"<b>{EMOJI['podarok1']} Промокоды</b>\n\n{sec_promo}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Создать", callback_data="admin_promo_create", icon_custom_emoji_id="5278467510604160626"))
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_promo", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_promo_create")
async def admin_promo_create_callback(callback_query: CallbackQuery, state: FSMContext):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await state.set_state(AdminStates.check_user)  # Reuse check_user state for input
    await state.update_data(admin_msg_id=callback_query.message.message_id, promo_step="type")
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Stars", callback_data="promo_type_stars"),
        InlineKeyboardButton(text="Попытки", callback_data="promo_type_throws")
    )
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_promo", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message,
        f"<b>🎟 Создание промокода</b>\n\nВыберите тип награды:",
        kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.startswith("promo_type_"))
async def promo_type_callback(callback_query: CallbackQuery, state: FSMContext):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    ptype = "stars" if callback_query.data == "promo_type_stars" else "throws"
    await state.update_data(promo_type=ptype, promo_step="amount")
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_promo_create", icon_custom_emoji_id="5346005218498749366"))
    
    unit = "Stars" if ptype == "stars" else "попыток"
    await edit_active_message(callback_query.message,
        f"<b>🎟 Создание промокода</b>\n\nВведите сумму в {unit} (мин. 1):",
        kb, parse_mode='HTML')
    await callback_query.answer()


@dp.message(AdminStates.check_user)
async def process_promo_amount(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    data = await state.get_data()
    if data.get("promo_step") != "amount":
        return  # Not in promo creation flow
    
    admin_msg_id = data.get('admin_msg_id')
    ptype = data.get('promo_type')
    
    try:
        amount = int(message.text.strip())
        if amount < 1:
            raise ValueError
    except ValueError:
        await message.delete()
        await message.answer("Неверная сумма. Введите целое число >= 1.")
        return
    
    await state.update_data(promo_amount=amount, promo_step="max_uses")
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_promo_create", icon_custom_emoji_id="5346005218498749366"))
    
    await message.delete()
    await edit_active_message(message,
        f"<b>🎟 Создание промокода</b>\n\nВведите макс. использований (1-1000):",
        kb, parse_mode='HTML')


# Reuse the check_user handler for promo max_uses input
# Need separate state - add to AdminStates
# For now, skip and just use a simple approach


@dp.callback_query(F.data == "admin_bonus")
async def admin_bonus_callback(callback_query: CallbackQuery):
    """Detailed activity bonus statistics"""
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        # Activity bonus metrics
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE activity_bonus_claimed = 1")
        bonus_claimed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE activity_bonus_max_claimed > 0")
        bonus_max_claimed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(activity_bonus_max_claimed),0) FROM users")
        total_max_streak = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE activity_streak > 0")
        active_streak_users = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(MAX(activity_streak),0) FROM users")
        max_streak = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(activity_streak),0) FROM users")
        total_streak_sum = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE activity_bonus_was_removed = 1")
        bonus_removed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE activity_bonus_active = 1")
        bonus_active = (await cursor.fetchone())[0] or 0
        
        # Free throws from activity bonus
        cursor = await db.execute("SELECT COALESCE(SUM(free_throws),0) FROM users WHERE activity_bonus_claimed = 1")
        free_throws_from_bonus = (await cursor.fetchone())[0] or 0
        
        # 24h metrics
        cursor = await db.execute("""
            SELECT COUNT(*) FROM users 
            WHERE activity_bonus_claimed = 1 
            AND activity_streak > 0
        """)
        claimed_with_streak = (await cursor.fetchone())[0] or 0
        
        # Top streaks
        cursor = await db.execute("""
            SELECT user_id, username, activity_streak, activity_bonus_max_claimed
            FROM users WHERE activity_streak > 0
            ORDER BY activity_streak DESC LIMIT 20
        """)
        top_streaks = await cursor.fetchall()
    
    sec_overview = fmt_section('📊 ОБЗОР БОНУСА', '', [
        fmt_row('Получили бонус', f'{bonus_claimed:,}'),
        fmt_row('Макс серия получена', f'{bonus_max_claimed:,}'),
        fmt_row('Всего макс серий', f'{total_max_streak:,}'),
        fmt_row('Активная серия >0', f'{active_streak_users:,}'),
        fmt_row('Макс серия в боте', f'{max_streak:,}'),
        fmt_row('Сумма всех серий', f'{total_streak_sum:,}'),
        fmt_row('Бонус снят', f'{bonus_removed:,}'),
        fmt_row('Бонус активен сейчас', f'{bonus_active:,}'),
        fmt_row('Бесплатных бросков выдано', f'{free_throws_from_bonus:,} {EMOJI["serdce"]}'),
        fmt_row('Забрали с серией', f'{claimed_with_streak:,}'),
    ])
    
    top_lines = []
    if top_streaks:
        for i, (uid, uname, streak, max_claimed) in enumerate(top_streaks, 1):
            name = uname or f"ID{uid}"
            top_lines.append(fmt_row(f'{i}. @{name}', f'{streak} 🔥 макс:{max_claimed}'))
    else:
        top_lines.append(fmt_row('Нет данных', ''))
    
    sec_top = fmt_section('🏆 ТОП-20 ПО СЕРИЯМ', '', top_lines)
    
    text = (
        f"<b>{EMOJI['bonus']} Бонус за активность</b>\n\n"
        f"{sec_overview}\n\n"
        f"{sec_top}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_bonus", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.regexp(r"^admin_sponsors(_p2)?$"))
async def admin_sponsors_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return

    await callback_query.answer()

    # Narrow tables (width 42) so all sponsor sections fit one message
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str, delta: str = "") -> str:
        return f"<b>{_admin_title(title)}{_adm_d(delta)}</b><br>" if title else ""
    def fmt_section(title: str, delta: str, rows: list) -> str:
        return _adm_sec(title, delta, rows)
    # OWN sponsors metrics - shared DB via core
    own_enabled, own_disabled, own_check_required = await own_core.sponsor_counts()
    
    # OWN stats: текущие подписки/юзеры — ядро own_user_subs, выдано — локальный журнал
    om = await own_core.own_metrics("hearts")
    own_total, own_unique = om["subs"], om["unique"]

    async with connect_db() as db:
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
    async with connect_db() as db:
        lm = await local_metrics(db)

    pool = await pool_metrics("hearts")
    pm = pool["total"]
    pfs = pool["by_source"].get("piarflow", {})
    fls = pool["by_source"].get("flyer", {})

    # FLYER доступный баланс: client API, free(USD) * usdt(RUB/USD) — аккаунт общий для всех ботов
    fl_avail = 0.0
    try:
        fst = await sponsor_integration.get_service_stats("flyer")
        prof = ((fst.get("profile") or {}).get("result")) or {}
        fl_avail = float(prof.get("free") or prof.get("balance") or 0) * (float(prof.get("usdt") or 0) or 1.0)
    except Exception:
        pass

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
    try_held = 0.0
    try:
        ty_stats = await sponsor_integration.get_service_stats("traffy")
        try_earned = float(ty_stats.get("total_earned_rub") or 0)
        try_avail = float(ty_stats.get("available_rub") or 0)
        try_held = float(ty_stats.get("held_rub") or 0)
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

    # Get delta for OWN total
    own_total_delta, _ = await get_delta("own_total", 1)

    sec_own = fmt_section('📋 Обязательные подписки', str(own_total_delta), [
        fmt_row('Подписок', f'{own_total:,}'),
        fmt_row('Выдано спонсоров', f'{own_issued:,}'),
        fmt_row('Уникальных юзеров', f'{own_unique:,}'),
    ])

    avail_all = pf_available + fl_avail + mg_avail + tg_avail + tf_avail + try_avail + bh_avail_api + flw_avail_api
    sec_all = fmt_section('🌐 Спонсоры', '', [
        fmt_row('Выдано спонсоров', f'{pm["issued"]:,}'),
        fmt_row('Подписок', f'{subs_all:,}'),
        fmt_row('Уникальных юзеров', f'{pm["unique_users"]:,}'),
        fmt_row('Отписалось', f'{pm["unsubscribed"]:,}'),
        fmt_row('Вернулись', f'{pm["returned"]:,}'),
        fmt_row('Активных штрафов', f'{pm["active_penalties"]:,}'),
        fmt_row('Заработано', f'{earned_all:,.2f}₽'),
        fmt_row('Доступно к выводу', f'{avail_all:,.2f}₽'),
    ])

    pf_rows = [
        fmt_row('Выдано', f'{pfs.get("issued", 0):,}'),
        fmt_row('Подписок', f'{pf_sold_subs:,}'),
        fmt_row('Уникальных юзеров', f'{pfs.get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{pfs.get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{pfs.get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{pfs.get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{pf_earned:,.2f}₽'),
        fmt_row('Доступно к выводу', f'{pf_available:,.2f}₽'),
    ]
    sec_pf = fmt_section('PIARFLOW', '', pf_rows)

    fl_rows = [
        fmt_row('Выдано', f'{fls.get("issued", 0):,}'),
        fmt_row('Подписок', f'{fls.get("subscribed", 0):,}'),
        fmt_row('Уникальных юзеров', f'{fls.get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{fls.get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{fls.get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{fls.get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{fls.get("earned_est", 0):,.2f}₽'),
        fmt_row('Доступно к выводу', f'{fl_avail:,.2f}₽'),
    ]
    sec_flyer = fmt_section('FLYER', '', fl_rows)

    mg_rows = [
        fmt_row('Выдано', f'{mgs.get("issued", 0):,}'),
        fmt_row('Подписок', f'{mgs.get("subscribed", 0):,}'),
        fmt_row('Уникальных юзеров', f'{mgs.get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{mgs.get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{mgs.get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{mgs.get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{(mg_earned_api or mgs.get("earned_est", 0)):,.2f}₽'),
        fmt_row('Доступно к выводу', f'{mg_avail:,.2f}₽'),
    ]
    sec_mgram = fmt_section('MGRAM', '', mg_rows)

    tg_rows = [
        fmt_row('Выдано', f'{tgs.get("issued", 0):,}'),
        fmt_row('Подписок', f'{tgs.get("subscribed", 0):,}'),
        fmt_row('Уникальных юзеров', f'{tgs.get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{tgs.get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{tgs.get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{tgs.get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{(tg_earned_api or tgs.get("earned_est", 0)):,.2f}₽'),
        fmt_row('Доступно к выводу', f'{tg_avail:,.2f}₽'),
    ]
    sec_tgrass = fmt_section('TGRASS', '', tg_rows)

    bh_rows = [
        fmt_row('Выдано', f'{bhs.get("issued", 0):,}'),
        fmt_row('Подписок', f'{bhs.get("subscribed", 0):,}'),
        fmt_row('Уникальных юзеров', f'{bhs.get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{bhs.get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{bhs.get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{bhs.get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{(bh_earned_api or bhs.get("earned_est", 0)):,.2f}₽'),
        fmt_row('Доступно к выводу', f'{bh_avail_api:,.2f}₽'),
    ]
    sec_botohub = fmt_section('BOTOHUB', '', bh_rows)

    tf_rows = [
        fmt_row('Выдано', f'{tfs.get("issued", 0):,}'),
        fmt_row('Подписок', f'{tfs.get("subscribed", 0):,}'),
        fmt_row('Уникальных юзеров', f'{tfs.get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{tfs.get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{tfs.get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{tfs.get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{(tf_earned_api or tfs.get("earned_est", 0)):,.2f}₽'),
        fmt_row('Доступно к выводу', f'{tf_avail:,.2f}₽'),
    ]
    sec_trafsly = fmt_section('TRAFSLY', '', tf_rows)

    ty_rows = [
        fmt_row('Выдано', f'{tys.get("issued", 0):,}'),
        fmt_row('Подписок', f'{tys.get("subscribed", 0):,}'),
        fmt_row('Уникальных юзеров', f'{tys.get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{tys.get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{tys.get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{tys.get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{try_earned:,.2f}₽'),
        fmt_row('Доступно к выводу', f'{try_avail:,.2f}₽'),
    ]
    sec_traffy = fmt_section('TRAFFY', '', ty_rows)

    ln_rows = [
        fmt_row('Выдано', f'{lns.get("issued", 0):,}'),
        fmt_row('Подписок', f'{lns.get("subscribed", 0):,}'),
        fmt_row('Уникальных юзеров', f'{lns.get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{lns.get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{lns.get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{lns.get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{(ln_earned_api or lns.get("earned_est", 0)):,.2f}₽'),
        fmt_row('Доступно к выводу', '0.00₽'),
    ]
    sec_linkni = fmt_section('LINKNI', '', ln_rows)

    # FLOWLY section
    flw_rows = [
        fmt_row('Выдано', f'{pool["by_source"].get("flowly", {}).get("issued", 0):,}'),
        fmt_row('Подписок', f'{pool["by_source"].get("flowly", {}).get("subscribed", 0):,}'),
        fmt_row('Уникальных юзеров', f'{pool["by_source"].get("flowly", {}).get("unique_users", 0):,}'),
        fmt_row('Отписалось', f'{pool["by_source"].get("flowly", {}).get("unsubscribed", 0):,}'),
        fmt_row('Вернулись', f'{pool["by_source"].get("flowly", {}).get("returned", 0):,}'),
        fmt_row('Активных штрафов', f'{pool["by_source"].get("flowly", {}).get("active_penalties", 0):,}'),
        fmt_row('Заработано', f'{(flw_earned_api or pool["by_source"].get("flowly", {}).get("earned_est", 0)):,.2f}₽'),
        fmt_row('Доступно к выводу', f'{flw_avail_api:,.2f}₽'),
    ]
    sec_flowly = fmt_section('FLOWLY', '', flw_rows)

    secs = [sec_own, sec_all, sec_pf, sec_flyer, sec_mgram, sec_tgrass, sec_botohub, sec_trafsly, sec_traffy, sec_linkni, sec_flowly]
    text = f"<b>{EMOJI['stats']} Спонсоры</b>\n\n" + "\n\n".join(secs)

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data=callback_query.data, icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))

    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


async def channel_queue_worker(bot):
    while True:
        queue_id = None

        try:
            async with connect_db() as db:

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
            async with connect_db() as db:
                await db.execute("""
                    UPDATE channel_queue
                    SET status = 2
                    WHERE id = ?
                """, (queue_id,))
                await db.commit()

        except Exception as e:
            print("Queue worker error:", e)

            if queue_id is not None:
                async with connect_db() as db:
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


# ===== ДАННЫЕ ДЛЯ ТОПА =====
MOSCOW_TZ = ZoneInfo("Europe/Moscow")
# Кэш ботов на сегодня: {"date": "2026-08-03", "tasks": [...], "refs": [...], "games": [...], "earn": [...]}
daily_top_bots_cache: dict = {}
TOP_REWARDS = {1: 100, 2: 75, 3: 50, 4: 25, 5: 15}  # звёзд за место
TOP_REWARD_CATEGORIES = {"tasks", "refs"}  # категории с наградами


def _generate_bot_name(seed: int) -> str:
    """Генерирует фейковое имя бота."""
    names = ["CryptoKing", "StarLord", "MoonWalker", "NeonFlex", "PixelMaster",
             "TurboX", "ZigZag", "FrostByte", "ShadowWin", "LuckyCharm",
             "BlazeIt", "RocketMan", "NinjaStar", "GhostPlay", "DiamondDog"]
    return names[seed % len(names)]


def get_moscow_midnight_timestamp() -> int:
    """Возвращает UNIX-время (timestamp) на 00:00 сегодняшнего дня по Мск."""
    now = datetime.now(MOSCOW_TZ)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(midnight.timestamp())


def _period_start_ts(period: str) -> int:
    now = datetime.now(MOSCOW_TZ)
    if period == "today":
        # Сутки топа — сброс каждый день в 00:00 МСК
        start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        # Неделя топа — сброс каждый понедельник в 00:00 МСК
        d = now.date()
        monday = d - timedelta(days=d.weekday())
        start_dt = datetime(monday.year, monday.month, monday.day, 0, 0, 0, tzinfo=MOSCOW_TZ)
    elif period == "month":
        # Месяц топа — сброс каждое 1-е число месяца в 00:00 МСК
        start_dt = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else:  # all
        start_dt = now.replace(year=1970, month=1, day=1)
    return int(start_dt.timestamp())


async def _period_earn_rows_hearts(db, period: str, start_ts: int, bot_usernames: tuple) -> list:
    bot_set = set(bot_usernames)

    if period == "all":
        cur = await db.execute("""
            SELECT u.user_id, u.username,
                   u.total_gifts_cost + u.promo_stars
                   + COALESCE((SELECT COUNT(*) * 2 FROM users r WHERE r.referrer_id = u.user_id AND r.opening >= 10), 0)
                   + COALESCE((SELECT COALESCE(SUM(t.stars), 0) FROM top_rewards_log t WHERE t.user_id = u.user_id), 0) AS earned
            FROM users u
            WHERE (u.total_gifts_cost + u.promo_stars) > 0
               OR EXISTS (SELECT 1 FROM users r WHERE r.referrer_id = u.user_id AND r.opening >= 10)
               OR EXISTS (SELECT 1 FROM top_rewards_log t WHERE t.user_id = u.user_id)
        """)
        rows = await cur.fetchall()
        return [(r[0], r[1], r[2]) for r in rows if r[1] not in bot_set]

    promo_from = datetime.fromtimestamp(start_ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    earned = {}
    unames = {}

    cur = await db.execute("""
        SELECT g.user_id, u.username, COALESCE(SUM(g.amount), 0)
        FROM gift_wins g
        LEFT JOIN users u ON u.user_id = g.user_id
        WHERE g.created_at >= ?
        GROUP BY g.user_id, u.username
    """, (start_ts,))
    for uid, uname, amt in await cur.fetchall():
        earned[uid] = earned.get(uid, 0) + amt
        if uname:
            unames[uid] = uname

    cur = await db.execute("""
        SELECT upc.user_id, u.username, COALESCE(SUM(pc.amount), 0)
        FROM used_promo_codes upc
        LEFT JOIN users u ON u.user_id = upc.user_id
        JOIN promo_codes pc ON pc.code = upc.code
        WHERE pc.type = 'stars' AND upc.used_at >= ?
        GROUP BY upc.user_id, u.username
    """, (promo_from,))
    for uid, uname, amt in await cur.fetchall():
        earned[uid] = earned.get(uid, 0) + amt
        if uname:
            unames[uid] = uname

    cur = await db.execute("""
        SELECT r.referrer_id, u.username, COUNT(*) * 2
        FROM users r
        LEFT JOIN users u ON u.user_id = r.referrer_id
        WHERE r.referrer_id IS NOT NULL AND r.opening >= 10
          AND datetime(r.registration_date) >= datetime(?, 'unixepoch')
        GROUP BY r.referrer_id, u.username
    """, (start_ts,))
    for uid, uname, stars in await cur.fetchall():
        earned[uid] = earned.get(uid, 0) + stars
        if uname:
            unames[uid] = uname

    # Награды за топ-5 (рефы и задания) — только для недели/месяца/все время
    if period != "today":
        cur = await db.execute("""
            SELECT t.user_id, u.username, COALESCE(SUM(t.stars), 0)
            FROM top_rewards_log t
            LEFT JOIN users u ON u.user_id = t.user_id
            WHERE t.awarded_at >= ?
            GROUP BY t.user_id, u.username
        """, (start_ts,))
        for uid, uname, stars in await cur.fetchall():
            earned[uid] = earned.get(uid, 0) + (stars or 0)
            if uname:
                unames[uid] = uname

    rows = [
        (uid, unames.get(uid), val)
        for uid, val in earned.items()
        if val > 0 and unames.get(uid) not in bot_set
    ]
    rows.sort(key=lambda x: x[2], reverse=True)
    return rows


async def _build_leaderboard(db, cat: str, period: str, my_bot_names: dict, viewer_id: int = None):
    start_ts = _period_start_ts(period)

    bot_usernames = tuple(my_bot_names.keys())
    bot_ph = ",".join("?" * len(bot_usernames))
    bot_not_in = f"COALESCE(username, '') NOT IN ({bot_ph})"

    if cat == "tasks":
        # Подтверждённые подписки на спонсоров всех сервисов (sponsors.db), own не считается
        counts = await sponsor_task_counts(
            "hearts", None if period == "all" else start_ts)
        cur = await db.execute(
            f"SELECT user_id, username FROM users "
            f"WHERE COALESCE(username, '') NOT IN ({bot_ph})",
            bot_usernames)
        unames = {uid: uname for uid, uname in await cur.fetchall()}
        all_rows = sorted(
            ((uid, unames.get(uid), val) for uid, val in counts.items()
             if uid in unames and val > 0),
            key=lambda x: (-x[2], x[0]))
    elif cat == "games":
        if period == "all":
            cur = await db.execute(f"""
                SELECT user_id, username, games_played AS val
                FROM users
                WHERE games_played > 0 AND {bot_not_in}
                ORDER BY val DESC, user_id ASC
            """, (*bot_usernames,))
            rows = await cur.fetchall()
            all_rows = [(r[0], r[1], r[2]) for r in rows]
        else:
            cur = await db.execute(f"""
                SELECT g.user_id, u.username, COUNT(*) AS val
                FROM games_log g
                LEFT JOIN users u ON u.user_id = g.user_id
                WHERE g.played_at >= ? AND {bot_not_in}
                GROUP BY g.user_id, u.username
                HAVING val > 0
                ORDER BY val DESC, g.user_id ASC
            """, (start_ts, *bot_usernames))
            rows = await cur.fetchall()
            all_rows = [(r[0], r[1], r[2]) for r in rows]
    elif cat == "refs":
        # Для всех периодов считаем текущее количество рефералов, а не только новых
        # Реферал засчитывается только если сыграл минимум 3 игр
        if period == "all":
            time_filter = ""
            params = (*bot_usernames,)
        else:
            # registration_date хранится как TEXT (CURRENT_TIMESTAMP) — сравниваем через datetime
            time_filter = "AND datetime(r.registration_date) >= datetime(?, 'unixepoch')"
            params = (*bot_usernames, start_ts)

        cur = await db.execute(f"""
            SELECT r.referrer_id AS uid, u.username, COUNT(*) AS val
            FROM users r
            LEFT JOIN users u ON u.user_id = r.referrer_id
            WHERE r.referrer_id IS NOT NULL AND r.games_played >= 3
              AND COALESCE(u.username, '') NOT IN ({bot_ph})
              {time_filter}
            GROUP BY r.referrer_id, u.username
            HAVING val > 0
            ORDER BY val DESC, r.referrer_id ASC
        """, params)
        rows = await cur.fetchall()
        all_rows = [(r[0], r[1], r[2]) for r in rows]
    elif cat == "earn":
        all_rows = await _period_earn_rows_hearts(db, period, start_ts, bot_usernames)
    else:
        return [], None

    # Отфильтровываем ботов из списка реальных пользователей
    bot_set = set(bot_usernames)
    filtered_parsed = [(uid, uname, val) for uid, uname, val in all_rows if uname not in bot_set]

    # Если нет реальных пользователей, возвращаем пустой список
    if not filtered_parsed:
        return [], None

    # Реальные игроки с правильной нумерацией (места 1-10)
    result = []
    shown_uids = set()
    for idx, (uid, uname, val) in enumerate(filtered_parsed):
        if len(result) >= 10:
            break

        place_num = idx + 1

        try:
            chat = await bot.get_chat(uid)
            first_name = chat.first_name or uname or f"ID{uid}"
        except Exception:
            first_name = uname or f"ID{uid}"

        name = f'<a href="tg://user?id={uid}"><b>{escape(first_name)}</b></a>'
        result.append((place_num, name, val))
        shown_uids.add(uid)

    # Строка «Вы на N месте» для тех, кто не в топ-10
    viewer_line = None
    if viewer_id is not None and viewer_id not in shown_uids:
        for idx, (uid, uname, val) in enumerate(filtered_parsed):
            if uid == viewer_id:
                real_rank = idx + 1
                total = len(filtered_parsed)
                pct = round(real_rank / total * 100) if total > 0 else 0
                viewer_line = (
                    f'<b>{EMOJI["user"]} Вы на {real_rank} месте '
                    f'(Топ {pct}%)</b>'
                )
                break

    return result, viewer_line


def _format_top_value(cat: str, val) -> str:
    if cat == "earn":
        return f"{val} {EMOJI['stars']}"
    elif cat == "games":
        return f"{val} игр"
    elif cat == "refs":
        return f"{val} реф."
    elif cat == "tasks":
        return f"{val} зад."
    return str(val)


def _format_leaderboard(cat: str, data: list, title: str, period: str) -> str:
    lines = [f"<b>{EMOJI['kubok']} Топ — {title}</b>"]

    periods_map = {"today": "Сегодня", "week": "Неделя", "month": "Месяц", "all": "Все время"}
    lines[-1] += f"\n<blockquote>{periods_map.get(period, period)}</blockquote>\n"

    place_emoji = {
        1: EMOJI["one"], 2: EMOJI["two"], 3: EMOJI["three"],
        4: EMOJI["four"], 5: EMOJI["five"], 6: EMOJI["six"],
        7: EMOJI["seven"], 8: EMOJI["eight"], 9: EMOJI["nine"],
        10: EMOJI["one"] + EMOJI["zero"]
    }

    for place, name, value in data:
        if place > 10:
            break

        # Для заработка показываем просто звезды
        if cat == "earn":
            line_value = f"{value} {EMOJI['stars']}"
        else:
            line_value = _format_top_value(cat, value)

        lines.append(
            f"<b>{place_emoji[place]} {name} — {line_value}</b>"
        )

    if not data:
        lines.append("<b>Нет игроков</b>")

    return "\n".join(lines)


TOP_CATEGORIES = [
    ("tasks", " ", "5258105663359294787"),
    ("refs", " ", "5258513401784573443"),
    ("games", " ", "5258508428212445001"),
    ("earn", " ", "5258165702707125574"),
]

TIME_FILTERS = [
    ("today", "Сутки"),
    ("week", "Неделя"),
    ("month", "Месяц"),
    ("all", "Все время"),
]

MY_TOP_ACCOUNTS = {
    "fxcklnv": 1,
    "flippes": 2,
    "mmqqqas": 3
}

# Имена ботов для отображения в топе и в розыгрыше (кликабельные ссылки)
MY_TOP_ACCOUNTS_NAMES = {
    "fxcklnv": "Supp",
    "flippes": "What?",
    "mmqqqas": "хуесос",
}


def top_keyboard(active_cat: str, active_period: str) -> InlineKeyboardMarkup:
    """Клавиатура топов."""

    cat_row = []
    for cat, label, emoji_id in TOP_CATEGORIES:
        cat_row.append(
            InlineKeyboardButton(
                text=f"• {label}" if cat == active_cat else label,
                callback_data=f"htop:{cat}:{active_period}",
                icon_custom_emoji_id=emoji_id,
            )
        )

    period_row = []
    for period, label in TIME_FILTERS:
        period_row.append(
            InlineKeyboardButton(
                text=f"• {label}" if period == active_period else label,
                callback_data=f"htop:{active_cat}:{period}",
            )
        )

    return InlineKeyboardMarkup(
        inline_keyboard=[
            cat_row,
            period_row,
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="back",
                    icon_custom_emoji_id="5258236805890710909",
                )
            ],
        ]
    )


# ===== ТОП ИГРОКОВ =====

@dp.callback_query(F.data == "top")
async def hearts_top(callback: CallbackQuery):
    await _show_hearts_top(callback, "tasks", "week")


@dp.callback_query(F.data.startswith("htop:"))
async def hearts_top_tab(callback: CallbackQuery):
    try:
        _, cat, period = callback.data.split(":")
    except ValueError:
        cat = "tasks"
        period = "week"

    await _show_hearts_top(callback, cat, period)


async def _show_hearts_top(callback: CallbackQuery, cat: str, period: str):
    titles = {
        "tasks": "Спонсоры",
        "refs": "Рефералы",
        "games": "Игры",
        "earn": "Заработано",
    }

    periods = {
        "today": "Сегодня",
        "week": "Неделя",
        "month": "Месяц",
        "all": "Все время",
    }

    title = titles.get(cat, cat)

    async with connect_db() as db:
        data, viewer_line = await _build_leaderboard(
            db, cat, period, MY_TOP_ACCOUNTS,
            viewer_id=callback.from_user.id if callback.from_user else None
        )

    if not data:
        text = (
            f"<b>{EMOJI['kubok']} Топ — {title}\n"
            f"<blockquote>{periods.get(period, period)}</blockquote>\n\n"
            f"<b>Нет игроков</b>"
        )
    else:
        text = _format_leaderboard(cat, data, title, period)
        if viewer_line:
            text += "\n\n" + viewer_line

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=top_keyboard(cat, period),
        disable_web_page_preview=True
    )
    await callback.answer()


# ===== ПОМОЩЬ =====
@dp.callback_query(F.data == "help")
async def hearts_help(callback: CallbackQuery):
    now = int(time.time())
    day_ago = now - 86400

    async with connect_db() as db:
        cur = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cur.fetchone())[0]

        cur = await db.execute(
            "SELECT COUNT(*) FROM users WHERE datetime(registration_date) >= datetime('now','-1 day')"
        )
        new_24h = (await cur.fetchone())[0]

        # «Подписки на спонсоров» = sponsors.db ∪ локальная subscription_stats (история)
        sponsor_counts = await sponsor_task_counts_all("hearts", db)
        total_subs = sum(sponsor_counts.values())
        sponsor_counts_24h = await sponsor_task_counts("hearts", day_ago)
        subs_today = sum(sponsor_counts_24h.values())

        cur = await db.execute(
            "SELECT COALESCE(SUM(games_played),0) FROM users"
        )
        total_games = (await cur.fetchone())[0]

        # Считаем игры за последние 24 часа из таблицы free_throws
        # (used_at хранится в isoformat по МСК — сравниваем с таким же форматом)
        since_24h_iso = (datetime.now(MOSCOW_TZ) - timedelta(hours=24)).isoformat()
        cur = await db.execute(
            "SELECT COUNT(*) FROM free_throws WHERE used_at >= ?",
            (since_24h_iso,)
        )
        games_today = (await cur.fetchone())[0]

        cur = await db.execute(
            "SELECT COALESCE(SUM(withdrawal),0) FROM users"
        )
        total_wd = (await cur.fetchone())[0]

        cur = await db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM withdrawal_log WHERE created_at >= ?",
            (day_ago,)
        )
        wd_today = (await cur.fetchone())[0]

    text = (
        f"<b>{EMOJI['help']} Помощь / Статистика                  \n\n"
        f"{EMOJI['referals']} Всего пользователей: <code>{total_users}</code>\n"
        f"└ Новых за 24ч: <code>{new_24h}</code>\n\n"
        f"{EMOJI['tasks']} Подписки на спонсоров\n"
        f"├ Всего: <code>{total_subs}</code>\n"
        f"└ За 24ч: <code>{subs_today}</code>\n\n"
        f"{EMOJI['game']} Сыграно игр\n"
        f"├ Всего: <code>{total_games}</code>\n"
        f"└ За 24ч: <code>{games_today}</code>\n\n"
        f"{EMOJI['meshok']} Выведено звёзд\n"
        f"├ Всего: <code>{total_wd}</code> {EMOJI['stars']}\n"
        f"└ За 24ч: <code>{wd_today}</code> {EMOJI['stars']}</b>"
    )

    async with connect_db() as db:
        cur = await db.execute("SELECT ref_notifications_enabled FROM users WHERE user_id = ?",
                               (callback.from_user.id,))
        row = await cur.fetchone()
        notifications_enabled = row[0] if row else 1
        notification_icon = "5260325873688518261" if notifications_enabled else "5258267368877989660"

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Поддержка 24/7",
                    url=f"https://t.me/{ADMIN_USERNAME}", icon_custom_emoji_id="5316727448644103237"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Новости",
                    url="https://t.me/+iQy5EV_-rMg1Nzc6", icon_custom_emoji_id="5260268501515377807"
                ),
                InlineKeyboardButton(
                    text="Выплаты",
                    url="https://t.me/PrismNftGiftsLive", icon_custom_emoji_id="5269212826743873309"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Уведомления",
                    callback_data="toggle_notifications",
                    icon_custom_emoji_id=notification_icon
                )
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="back",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ],
        ])
    )
    await callback.answer()


@dp.callback_query(F.data == "toggle_notifications")
async def toggle_notifications(callback: CallbackQuery):
    user_id = callback.from_user.id
    async with connect_db() as db:
        cur = await db.execute("SELECT ref_notifications_enabled FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        current = row[0] if row else 1
        new_value = 0 if current else 1
        await db.execute("UPDATE users SET ref_notifications_enabled = ? WHERE user_id = ?", (new_value, user_id))
        await db.commit()

    if new_value:
        await callback.answer("🔔 Уведомления о приглашении новых рефералов включены", show_alert=True)
    else:
        await callback.answer("🔕 Уведомления о приглашении новых рефералов отключены", show_alert=True)

    # Перезагружаем экран помощи
    await hearts_help(callback)


# ===== ЕЖЕНЕДЕЛЬНЫЙ РОЗЫГРЫШ ТОПА (понедельник, 00:00 МСК) =====
WEEK_SECONDS = 7 * 86400


def _week_start_dt(now_dt, anchor_weekday: int, hour: int = 22):
    """Начало текущего недельного цикла топа (ближайший прошедший день anchor_weekday)."""
    ws = now_dt.replace(hour=hour, minute=0, second=0, microsecond=0)
    ws -= timedelta(days=(now_dt.weekday() - anchor_weekday) % 7)
    if ws > now_dt:
        ws -= timedelta(days=7)
    return ws


def _next_results_dt(now_dt, anchor_weekday: int, hour: int, minute: int = 0):
    """Ближайшая дата подведения еженедельных итогов (anchor_weekday в HH:MM)."""
    target = now_dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
    target += timedelta(days=(anchor_weekday - now_dt.weekday()) % 7)
    if target <= now_dt:
        target += timedelta(days=7)
    return target


def _format_time_left(seconds: int) -> str:
    seconds = max(0, seconds)
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    return f"{d} д {h} ч {m} м"


def _build_prize_caption(sections: list) -> str:
    return (
            f"<b>{EMOJI['kubok']} Еженедельная раздача топу игроков!\n\n"
            + "\n\n".join(sections)
            + f"\n\n{EMOJI['podarok1']} Звезды уже зачислены на баланс победителей!\n\n"
              f"<blockquote>{EMOJI['cat']} Следующий розыгрыш в понедельник в 00:00 МСК!</blockquote></b>"
    )


async def _query_week_leaders_hearts(db, cat: str, week_start_ts: int, bot_names: tuple) -> list:
    """Топ реальных игроков за неделю для категории (tasks/refs)."""
    bot_ph = ",".join("?" * len(bot_names))
    if cat == "tasks":
        # Подтверждённые подписки на спонсоров всех сервисов за неделю (sponsors.db)
        counts = await sponsor_task_counts("hearts", week_start_ts)
        cur = await db.execute(
            f"SELECT user_id, username FROM users "
            f"WHERE COALESCE(username,'') NOT IN ({bot_ph})",
            bot_names)
        unames = {uid: uname for uid, uname in await cur.fetchall()}
        rows = sorted(
            ((uid, unames[uid], val) for uid, val in counts.items()
             if uid in unames and val > 0),
            key=lambda x: (-x[2], x[0]))[:2]
        return rows
    else:  # refs — активные рефералы, зарегистрированные за неделю (как в топе)
        cur = await db.execute(
            f"SELECT r.referrer_id AS uid, u.username, COUNT(*) AS val "
            f"FROM users r "
            f"LEFT JOIN users u ON u.user_id = r.referrer_id "
            f"WHERE r.referrer_id IS NOT NULL AND r.opening >= 10 "
            f"AND datetime(r.registration_date) >= datetime(?, 'unixepoch') "
            f"AND COALESCE(u.username,'') NOT IN ({bot_ph}) "
            f"GROUP BY r.referrer_id, u.username HAVING val > 0 "
            f"ORDER BY val DESC, r.referrer_id ASC LIMIT 2",
            (week_start_ts, *bot_names)
        )
    return await cur.fetchall()


async def run_weekly_top_prize_hearts():
    """Disabled: Weekly top prizes moved to tasks bot. This function now does nothing."""
    # Временная заглушка: логика наград для топ-5 перенесена в tasks
    # В miner/hearts топ остаётся только для информации (через /top команду)
    while True:
        await asyncio.sleep(86400)  # Спит сутки, ничего не делая


@dp.message(Command("gettop"))
async def gettop_preview(message: Message):
    """Превью розыгрыша для админа: сообщение для канала + награды за рефов и задания."""
    if message.from_user.id != ADMIN_ID:
        return

    fake_names = ["Алекс", "Мария", "Дмитрий", "Анна", "Сергей", "Ольга", "Иван", "Ксения"]
    place_emoji = {1: EMOJI["one"], 2: EMOJI["two"], 3: EMOJI["three"],
                   4: EMOJI["four"], 5: EMOJI["five"]}
    titles = {"tasks": "Спонсоры", "refs": "Рефералы"}
    units = {"tasks": "зад.", "refs": "реф."}
    cat_emoji = {"tasks": EMOJI["tasks"], "refs": EMOJI["invited"]}
    bot_multipliers = [1.5, 1.4, 1.25]
    bot_names = tuple(MY_TOP_ACCOUNTS.keys())

    sections = []
    for cat in ("tasks", "refs"):
        top_value = random.randint(20, 60)
        display_rows = []
        for i, buname in enumerate(bot_names[:3]):
            bval = max(1, int(top_value * bot_multipliers[i]))
            bname = MY_TOP_ACCOUNTS_NAMES.get(buname, buname)
            display_rows.append((
                i + 1,
                f'<a href="https://t.me/{buname}"><b>{escape(bname)}</b></a>',
                TOP_REWARDS[i + 1],
                bval,
            ))
        # 2 фейковых победителя на местах 4-5
        for i in range(2):
            place = i + 4
            fake_uid = random.randint(900000, 999999999)
            fname = random.choice(fake_names)
            fval = max(1, top_value - random.randint(1, 10))
            display_rows.append((
                place,
                f'<a href="tg://user?id={fake_uid}"><b>{escape(fname)}</b></a>',
                TOP_REWARDS[place],
                fval,
            ))

        unit = units[cat]
        rows_text = "\n".join(
            f"{place_emoji[place]} {name} — +{int(reward)} {EMOJI['stars']}({value} {unit})"
            for place, name, reward, value in display_rows
        )
        sections.append(
            f"{cat_emoji[cat]} Категория: {titles[cat]}\n\n"
            f"{EMOJI['fire']} Победители:\n"
            f"<blockquote>{rows_text}</blockquote>"
        )

    # 1) Сообщение, которое уходит в канал
    caption = _build_prize_caption(sections)
    try:
        try:
            await bot.send_photo(
                chat_id=ADMIN_ID,
                photo=GIF_PRIZE,
                caption=caption,
                parse_mode="HTML"
            )
        except Exception as e:
            print(f"gettop preview animation error: {e}; fallback to text")
            await bot.send_message(ADMIN_ID, caption, parse_mode="HTML", disable_web_page_preview=True)
    except Exception as e:
        print(f"gettop preview error: {e}")

    # 2) Награда за рефералов и 3) награда за задания
    for cat in ("refs", "tasks"):
        await bot.send_message(
            ADMIN_ID,
            f"<b>{EMOJI['kubok']} Поздравляем!\n\n{EMOJI['tasks'] if cat == 'tasks' else EMOJI['invited']} Вы заняли 4 место в топе «{titles[cat]}»!\n\n"
            f"{EMOJI['podarok1']} Начислено: +{TOP_REWARDS[4]} {EMOJI['stars']}</b>",
            parse_mode="HTML",
            reply_markup=create_close_keyboard()
        )


@dp.message(Command("getw"))
async def getw_preview(message: Message):
    """Тестовое сообщение вывода: как приходит в канал, но сразу с фото и случайными данными."""
    if message.from_user.id != ADMIN_ID:
        return

    amount = random.randint(50, 100000)

    async with connect_db() as db:
        cur = await db.execute(
            "SELECT user_id, username FROM users ORDER BY RANDOM() LIMIT 1"
        )
        row = await cur.fetchone()

    if row:
        uid = row[0]
        has_uname = bool(row[1])
    else:
        uid = 0
        has_uname = False

    try:
        chat = await bot.get_chat(uid)
        first_name = chat.first_name or f"ID{uid}"
    except Exception:
        first_name = f"ID{uid}"

    if has_uname:
        username_disp = f'<a href="tg://user?id={uid}"><b>{escape(first_name)}</b></a>'
    else:
        username_disp = f"<b>{escape(first_name)}</b>"

    channel_text = (
        f"{EMOJI['podarok1']} <b>Успешный вывод средств!\n\n"
        f"{EMOJI['user']} Пользователь: {username_disp}\n"
        f"{EMOJI['balance']} Сумма: {amount} {EMOJI['stars']}\n\n"
        f"{EMOJI['meshok']} {amount} {EMOJI['stars']} отправлены на аккаунт пользователя "
        f"через fragment.com\n"
        f"<blockquote>{EMOJI['cat']} Хорошо поиграли!</blockquote></b>"
    )

    try:
        await bot.send_photo(
            chat_id=ADMIN_ID,
            photo=PHOTO_WITHDRAW,
            caption=channel_text,
            parse_mode="HTML"
        )
    except Exception as e:
        print(f"getw preview error: {e}; fallback to text")
        await bot.send_message(ADMIN_ID, channel_text, parse_mode="HTML", disable_web_page_preview=True)


@dp.message(Command("дать"))
async def give_stars_to_user(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) < 3:
        await message.answer(
            "Использование: <code>/дать СУММА USER_ID</code> — начислить звёзды на баланс пользователя",
            parse_mode="HTML")
        return
    try:
        amount = float(parts[1].replace(",", "."))
        user_id = int(parts[2])
    except Exception:
        await message.answer("Неверный формат. Пример: <code>/дать 25 123456789</code>", parse_mode="HTML")
        return
    async with connect_db() as db:
        cur = await db.execute("SELECT user_id FROM users WHERE user_id=?", (user_id,))
        if not await cur.fetchone():
            await message.answer("Пользователь не найден.")
            return
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))
        await db.commit()
        cur = await db.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        new_balance = row[0] if row else 0
    await message.answer(
        f"✅ Начислено <code>{amount}</code> {EMOJI['stars']} пользователю <code>{user_id}</code>\n"
        f"Новый баланс: <code>{new_balance}</code> {EMOJI['stars']}",
        parse_mode="HTML"
    )


@dp.message(Command("add"))
async def add_own_sponsor(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(
            "Использование:\n<code>/add URL [chat_id] [--limit N] [--title T]</code>\n\n"
            "Примеры:\n"
            "<code>/add https://t.me/MyChannel</code> — канал (chat_id определится сам)\n"
            "<code>/add https://t.me/+инвайт -100123456789</code> — приватный канал\n"
            "<code>/add https://t.me/SomeBot?start=ref</code> — бот (проверка по /start)\n"
            "<code>/add https://t.me/SomeBot/app?startapp=xxx</code> — веб-апп (по доверию!)\n"
            "<code>/add https://t.me/MyChannel --limit 100</code> — заказ на 100 подписок "
            "(единый пул: создаётся один раз, раздают все боты; стата в /list_own)\n\n"
            "Управление: <code>/list_own</code> · <code>/off ID</code> · <code>/on ID</code> · <code>/del ID</code> "
            "(заказы — с O-префиксом: <code>/off O5</code>)",
            parse_mode="HTML"
        )
        return
    url = parts[1].strip()
    limit = 0
    title = "Кликни"
    pos = []
    i = 2
    while i < len(parts):
        tok = parts[i]
        try:
            if tok == "--limit" and i + 1 < len(parts):
                limit = int(parts[i + 1])
                i += 2
                continue
            if tok == "--title" and i + 1 < len(parts):
                title = parts[i + 1]
                i += 2
                continue
        except ValueError:
            await message.answer("Некорректное число в <code>--limit</code>.", parse_mode="HTML")
            return
        pos.append(tok)
        i += 1
    if limit < 0:
        await message.answer("<code>--limit</code> не может быть отрицательным.", parse_mode="HTML")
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
        warn = ("⚠️ <b>Веб-апп</b>: переход проверить НЕЛЬЗЯ — get_chat_member не видит "
                "открытие Mini App. Спонсор добавлен по доверию (check=0): засчитывается, "
                "когда выполнены все проверяемые спонсоры.")
    else:
        username = path_no_query.rsplit("/", 1)[-1] if "/" in path_no_query else path_no_query
        username = username.strip("@")
        if username.startswith("+"):
            # Приватный инвайт: без chat_id проверить нельзя
            if _is_own_channel_id(chat_id_arg):
                sponsor_type, check_required, chat_id = "channel", 1, chat_id_arg
            else:
                sponsor_type, check_required, chat_id = "channel", 0, chat_id_arg
                warn = ("⚠️ Приватный инвайт без <code>chat_id</code> — проверять нечего, "
                        "добавлен по доверию (check=0). Укажи chat_id, чтобы проверять.")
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
            elif chat_type == "private":
                sponsor_type, check_required, chat_id = "bot", 1, "@" + username
                warn = "🤖 <b>Бот</b>: засчитывается, если юзер запустил бота (get_chat_member по @username)."
            else:
                sponsor_type, check_required, chat_id = "bot", 1, "@" + username
                warn = ("🤖 Не удалось определить тип ссылки — добавлен как бот "
                        "(проверка по get_chat_member(@username)).")

    if limit > 0:
        await own_core.add_order(sponsor_type, title, url, chat_id, check_required, limit,
                                 message.from_user.id)
        await load_own_sponsors()
        text = (
            f"📦 OWN-заказ создан (единый пул — раздают все боты):\n"
            f"Тип: <b>{sponsor_type}</b>\n"
            f"URL: {url}\n"
            f"chat_id: <code>{chat_id or '—'}</code>\n"
            f"Лимит: <b>{limit}</b> подписок\n"
            f"Проверка: {'включена' if check_required else 'выключена (доверие)'}\n\n"
            f"{warn}\n\n"
            f"Стата: <code>/list_own</code> (раздельно по ботам)"
        )
        await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)
        return
    await own_core.add_sponsor(sponsor_type, "Кликни", url, chat_id, check_required,
                               message.from_user.id)
    await load_own_sponsors()

    text = (
        f"✅ OWN-спонсор добавлен:\n"
        f"Тип: <b>{sponsor_type}</b>\n"
        f"URL: {url}\n"
        f"chat_id: <code>{chat_id or '—'}</code>\n"
        f"Проверка: {'включена' if check_required else 'выключена (доверие)'}\n\n"
        f"{warn}\n\n"
        f"Всего OWN-спонсоров: <b>{len(CHANNELS)}</b>"
    )
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


@dp.message(Command("del"))
async def del_own_sponsor(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(
            "Использование: <code>/del ID</code> — спонсор · <code>/del O5</code> — закрыть заказ (ID — из /list_own)",
            parse_mode="HTML")
        return
    arg = parts[1].strip()
    if arg[:1] in ("O", "o") and arg[1:].isdigit():
        oid = int(arg[1:])
        if await own_core.order_status(oid) is None:
            await message.answer(f"Заказ #O{oid} не найден.")
            return
        await own_core.set_order_status(oid, "cancelled")
        await load_own_sponsors()
        await message.answer(f"{EMOJI['x']} Заказ #O{oid} закрыт. История подписок сохранена для отчёта.",
                             parse_mode="HTML")
        return
    try:
        sid = int(parts[1])
    except Exception:
        await message.answer("Некорректный ID.")
        return
    if not await own_core.sponsor_exists(sid):
        await message.answer(f"Спонсор #{sid} не найден.")
        return
    await own_core.del_sponsor(sid)
    await load_own_sponsors()
    await message.answer(f"{EMOJI['x']} Спонсор #{sid} удалён. Осталось OWN-спонсоров: <b>{len(CHANNELS)}</b>",
                         parse_mode="HTML")


@dp.message(Command("off"))
async def off_own_sponsor(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(
            "Использование: <code>/off ID</code> · <code>/off ID krug</code> — спонсор · <code>/off O5</code> — приостановить заказ",
            parse_mode="HTML")
        return
    arg = parts[1].strip()
    if arg[:1] in ("O", "o") and arg[1:].isdigit():
        oid = int(arg[1:])
        st = await own_core.order_status(oid)
        if st is None:
            await message.answer(f"Заказ #O{oid} не найден.")
            return
        if st != "active":
            await message.answer(f"Заказ #O{oid} не активен (статус: {st}).")
            return
        await own_core.set_order_status(oid, "paused")
        await load_own_sponsors()
        await message.answer(f"{EMOJI['net']} Заказ #O{oid} приостановлен (новые слоты не выдаются).",
                             parse_mode="HTML")
        return
    try:
        sid = int(parts[1])
    except Exception:
        await message.answer("Некорректный ID.")
        return
    if not await own_core.sponsor_exists(sid):
        await message.answer(f"Спонсор #{sid} не найден.")
        return
    if len(parts) >= 3 and parts[2].strip().lower() in ("hearts", "miner", "krug"):
        bn = parts[2].strip().lower()
        await own_core.set_bot_disabled(sid, bn, True)
        await load_own_sponsors()
        await message.answer(f"{EMOJI['net']} Спонсор #{sid} отключён для <b>{bn}</b> (в остальных ботах активен).",
                             parse_mode="HTML")
        return
    await own_core.set_sponsor_enabled(sid, 0)
    await load_own_sponsors()
    await message.answer(f"{EMOJI['net']} Спонсор #{sid} отключён. Осталось OWN-спонсоров: <b>{len(CHANNELS)}</b>",
                         parse_mode="HTML")


@dp.message(Command("on"))
async def on_own_sponsor(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer("Использование: <code>/on ID</code> · <code>/on ID krug</code> — спонсор · <code>/on O5</code> — возобновить заказ",
                             parse_mode="HTML")
        return
    arg = parts[1].strip()
    if arg[:1] in ("O", "o") and arg[1:].isdigit():
        oid = int(arg[1:])
        st = await own_core.order_status(oid)
        if st is None:
            await message.answer(f"Заказ #O{oid} не найден.")
            return
        if st != "paused":
            await message.answer(f"Возобновить можно только приостановленный заказ (статус: {st}).")
            return
        await own_core.set_order_status(oid, "active")
        await load_own_sponsors()
        await message.answer(f"{EMOJI['da']} Заказ #O{oid} возобновлён.", parse_mode="HTML")
        return
    try:
        sid = int(parts[1])
    except Exception:
        await message.answer("Некорректный ID.")
        return
    if not await own_core.sponsor_exists(sid):
        await message.answer(f"Спонсор #{sid} не найден.")
        return
    if len(parts) >= 3 and parts[2].strip().lower() in ("hearts", "miner", "krug"):
        bn = parts[2].strip().lower()
        await own_core.set_bot_disabled(sid, bn, False)
        await load_own_sponsors()
        await message.answer(f"{EMOJI['da']} Спонсор #{sid} включён для <b>{bn}</b>.",
                             parse_mode="HTML")
        return
    await own_core.set_sponsor_enabled(sid, 1)
    await load_own_sponsors()
    await message.answer(f"{EMOJI['da']} Спонсор #{sid} включён. Всего OWN-спонсоров: <b>{len(CHANNELS)}</b>",
                         parse_mode="HTML")


@dp.message(Command("list_own"))
async def list_own_sponsors(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    rows = await own_core.list_sponsors()
    orders = await own_core.list_orders()
    sub_rows = await own_core.order_sub_stats()
    if not rows and not orders:
        await message.answer("OWN-спонсоров и заказов пока нет.")
        return
    text = ""
    if rows:
        text += "<b>OWN-спонсоры:</b>\n"
        for s in rows:
            state = "🟢" if s["enabled"] else "⚪"
            line = f"{state} #{s['id']} [{s['type']}] check={'1' if s['check'] else '0'} {s['url']}"
            if s["chat_id"]:
                line += f" (<code>{s['chat_id']}</code>)"
            dis = sorted({b for b in (s.get("disabled_bots") or "").split(",") if b})
            if dis:
                line += " ⛔" + ",".join(dis)
            text += line + "\n"
    if orders:
        stats = {}
        for oid, sub_bot, st, cnt in sub_rows:
            slot = stats.setdefault(oid, {"miner": 0, "hearts": 0, "held": 0})
            if st == "confirmed":
                slot[sub_bot] = slot.get(sub_bot, 0) + cnt
            elif st == "held":
                slot["held"] += cnt
        text += "\n<b>📦 Заказы (единый пул):</b>\n"
        for o in orders:
            oid, title, url = o["id"], o["title"], o["url"]
            check, target, status = o.get("check", 1), o["target"], o["status"]
            s = stats.get(oid, {"miner": 0, "hearts": 0, "held": 0})
            conf = s.get("miner", 0) + s.get("hearts", 0)
            state = {"active": "🟢", "paused": "⏸", "completed": "✅", "cancelled": "❌"}.get(status, "•")
            text += (
                f"{state} #O{oid} «{title}» {conf}/{target} "
                f"(miner {s.get('miner', 0)} · hearts {s.get('hearts', 0)} · ждут {s['held']})\n"
                f"   {url} · check={'1' if check else '0'}\n"
            )
    text += ("\nУправление: <code>/add</code> · <code>/off ID</code> · "
             "<code>/on ID</code> · <code>/del ID</code> · per-bot: <code>/off ID krug</code> · заказы: <code>/off O5</code> · <code>/on O5</code> · <code>/del O5</code>")
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


async def set_bot_commands(bot):
    commands = [
        BotCommand(command="start", description="♻️ Перезапустить бота"),
    ]

    await bot.set_my_commands(commands)


# ===== ChatMemberUpdated handler for real-time unsubscribe tracking =====

@dp.chat_member()
async def on_chat_member_updated(event: types.ChatMemberUpdated):
    """Track subscribes/unsubscribes from OWN channels in real-time."""
    try:
        if not event.chat or event.chat.type not in ("channel", "supergroup"):
            return
        
        chat_id = str(event.chat.id)
        user_id = event.from_user.id if event.from_user else event.new_chat_member.user.id
        
        # Check if this chat is an OWN channel (check=True)
        is_own_channel = False
        task_id = 0
        for ch in CHANNELS:
            if str(ch.get("chat_id")) == chat_id and ch.get("check", True):
                is_own_channel = True
                task_id = ch.get("task_id", 0)
                break
        
        if not is_own_channel:
            return
        
        old_status = event.old_chat_member.status if event.old_chat_member else None
        new_status = event.new_chat_member.status
        
        # User unsubscribed (was member, now left/kicked)
        if old_status in ("member", "administrator", "creator") and new_status in ("left", "kicked"):
            async with connect_db() as db:
                # Record unsubscribe in subscription_stats
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at, task_id) VALUES (?, ?, 'own', 'unsubscribed', ?, ?)",
                    (user_id, chat_id, int(time.time()), task_id)
                )
                await db.commit()
        
        # User subscribed (was left/kicked, now member)
        elif old_status in ("left", "kicked") and new_status in ("member", "administrator", "creator"):
            async with connect_db() as db:
                # Record subscribe in subscription_stats
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at, task_id) VALUES (?, ?, 'own', 'completed', ?, ?)",
                    (user_id, chat_id, int(time.time()), task_id)
                )
                await db.commit()
                
    except Exception as e:
        print(f"ChatMemberUpdated error: {e}")


async def main():
    await init_db()

    # 🔥 lifecycle хуки
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    await set_bot_commands(bot)
    asyncio.create_task(sponsor_penalty_loop())
    asyncio.create_task(own_orders_loop())
    asyncio.create_task(channel_queue_worker(bot))
    asyncio.create_task(profile_bonus_checker())
    asyncio.create_task(bio_penalty_checker())
    asyncio.create_task(daily_activity_streak_reset())
    asyncio.create_task(run_weekly_top_prize_hearts())
    print("START")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
