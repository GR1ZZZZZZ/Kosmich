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
from aiogram.types import (Message, InlineKeyboardMarkup, InlineKeyboardButton,CallbackQuery, BotCommand, ContentType, LabeledPrice, InputRichMessage,)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sponsors_core import SponsorIntegration
from sponsors_core.stats import piarflow_metrics, local_metrics, pool_metrics, sponsors_earned, sponsor_task_counts, sponsor_task_counts_all, user_sponsor_stats
from sponsors_core.db import get_penalty_metrics
from sponsors_core import penalty as sponsor_penalty
from sponsors_core import own as own_core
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

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN_MINER", "8660441666:AAH2do6-zWS423IxRKTZiL2BizqkDsVhN3w")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8564635772"))
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "HETHETHETHETHETHETHETHETHET")
BOT_USERNAME = os.getenv("BOT_USERNAME_MINER", "stars_hourly_bot")
BONUS_TEXT = os.getenv("BONUS_TEXT", "@PrismG1fts")
Channel_Live = os.getenv("CHANNEL_LIVE", "https://t.me/PrismNftGiftsLive")
CHANNEL = os.getenv("CHANNEL_MINER", "https://t.me/+iQy5EV_-rMg1Nzc6")
CHANNEL_ID = os.getenv("CHANNEL_ID_MINER", "-1003930565508")
# Замени file_id на свой
GIF_PRIZE = os.getenv("GIF_PRIZE_MINER") or os.getenv("GIF_PRIZE", "AgACAgIAAxkBAAJp-2p303ucHtWC7EWJmk1_GvbQ46mBAAJwG2sbYSnAS3JzP-jgFeh7AQADAgADeQADPQQ")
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
DB_PATH = Path(os.getenv("DB_PATH_MINER", "data/miner_users.db"))

def get_db_path() -> str:
    return str(DB_PATH)

BOT_NAME = "miner"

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





PHOTO_WITHDRAW = "AgACAgIAAxkBAAJqAWp36HBHvC0omOCwGktO3NIT8FnjAAKQG2sbYSnAS8hNFphv4-mrAQADAgADeQADPQQ"

EMOJI = {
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
    "fire": '<tg-emoji emoji-id="5244730426529963872">⭐️</tg-emoji>',
    "meshok": '<tg-emoji emoji-id="4965219701572503640">⭐️</tg-emoji>',
    "help": '<tg-emoji emoji-id="5409181322679706928">⭐️</tg-emoji>',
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
    "galka": '<tg-emoji emoji-id="5364035134725043602">⭐️</tg-emoji>',
    "tasks": '<tg-emoji emoji-id="5258260149037965799">⭐️</tg-emoji>',
    "flyer": '<tg-emoji emoji-id="5472422439780629263">⭐️</tg-emoji>',
    "piarflow": '<tg-emoji emoji-id="5429351580023429904">⭐️</tg-emoji>',
    "winrate": '<tg-emoji emoji-id="5258391025281408576">⭐️</tg-emoji>',
    "loading": '<tg-emoji emoji-id="5256191654133516260">⭐️</tg-emoji>',
    "fullblue": '<tg-emoji emoji-id="5208599499483667310">⭐️</tg-emoji>',
    "needblue": '<tg-emoji emoji-id="5208447165583610377">⭐️</tg-emoji>',
    "tg": '<tg-emoji emoji-id="5258073068852485953">⭐️</tg-emoji>',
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
    "kubok": '<tg-emoji emoji-id="5244590801438138696">⭐️</tg-emoji>',
    "trophy": '<tg-emoji emoji-id="5280769763398671636">⭐️</tg-emoji>',
    "invited": '<tg-emoji emoji-id="5258513401784573443">⭐️</tg-emoji>',
    "raketa": '<tg-emoji emoji-id="5283080528818360566">⭐️</tg-emoji>',
    "kolco": '<tg-emoji emoji-id="5280651583078556009">⭐️</tg-emoji>',
    "almaz": '<tg-emoji emoji-id="5280922999241859582">⭐️</tg-emoji>',

    "fire1": '<tg-emoji emoji-id="5316575411096793947">⭐️</tg-emoji>',
    "fire2": '<tg-emoji emoji-id="5317053114539324216">⭐️</tg-emoji>',
    "fire3": '<tg-emoji emoji-id="5316994904847560645">⭐️</tg-emoji>',
    "fire4": '<tg-emoji emoji-id="5318832678403846713">⭐️</tg-emoji>',
    "fire5": '<tg-emoji emoji-id="5316521079760498358">⭐️</tg-emoji>',
    "fire6": '<tg-emoji emoji-id="5316661873083430806">⭐️</tg-emoji>',
    "fire7": '<tg-emoji emoji-id="5318868545675736169">⭐️</tg-emoji>',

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
    "cryptobot": '<tg-emoji emoji-id="5361914370068613491">⭐️</tg-emoji>',
    "xrocket": '<tg-emoji emoji-id="5415897719522744378">⭐️</tg-emoji>',
    "dollar": '<tg-emoji emoji-id="5431647832748612816">💲</tg-emoji>',
    "promo_reward": '<tg-emoji emoji-id="5224257782013769471">🎁</tg-emoji>',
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
    "cat": '<tg-emoji emoji-id="5337260982911655617">⭐️</tg-emoji>',
    "fuck": '<tg-emoji emoji-id="5404851570443558493">⭐️</tg-emoji>',
    "sub_lock": '<tg-emoji emoji-id="5891184096192763888">🔒</tg-emoji>',
    "sub_hint": '<tg-emoji emoji-id="5231102735817918643">💡</tg-emoji>',
    "check_btn": '<tg-emoji emoji-id="5938252440926163756">✅</tg-emoji>',
    "sub_click": '<tg-emoji emoji-id="5274008024585871702">👆</tg-emoji>',
    "back": '<tg-emoji emoji-id="5258236805890710909">⬅️</tg-emoji>',
}

def emoji_id(key: str) -> str:
    """Extract numeric emoji ID from EMOJI[key] for icon_custom_emoji_id"""
    val = EMOJI[key]
    if val.startswith('<tg-emoji emoji-id="'):
        return val.split('"')[1]
    return val

COOLDOWN = 2.5
last_click = {}

# Защита от параллельных проверок подписок одним пользователем
# (двойное нажатие «Проверить» → два BEGIN IMMEDIATE → database is locked
# и «бесконечная проверка»).
_checking_users: set = set()
_MINER_START_COOLDOWN_SECONDS = 1
_miner_start_ts: dict = {}


def _acquire_check(user_id: int) -> bool:
    if user_id in _checking_users:
        return False
    _checking_users.add(user_id)
    return True


def _release_check(user_id: int) -> None:
    _checking_users.discard(user_id)


async def is_subscribed(bot: Bot, user_id: int) -> bool:
    # Свои каналы — разовая задача: после подписки (own_reward_given) больше не проверяются
    if await own_channels_completed(user_id):
        return True
    available_channels = await get_available_own_channels(user_id)
    
    # Check channels in parallel with timeout (like hearts.py)
    async def check_one(ch):
        if not ch.get("check", True):
            return True
        if not _is_own_channel_id(ch.get("chat_id")):
            # Бот-спонсор (@username): переход в бота необратим, отписку проверить
            # нельзя — считаем подписанным (как в check_own_channels_subscription).
            return True
        try:
            member = await asyncio.wait_for(
                bot.get_chat_member(
                    chat_id=ch["chat_id"],
                    user_id=user_id
                ),
                timeout=5.0
            )
            return member.status in ("member", "administrator", "creator")
        except asyncio.TimeoutError:
            # Timeout — не считаем отпиской
            return True
        except Exception:
            # Ошибка проверки — не считаем отпиской
            return True
    
    results = await asyncio.gather(*[check_one(ch) for ch in available_channels])
    return all(results)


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
                icon_custom_emoji_id="5274008024585871702"
            ))

    # По 2 кнопки в ряд
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]

    # КНОПКА ПРОВЕРКИ (всегда внизу отдельным рядом)
    rows.append([
        InlineKeyboardButton(
            text="Проверить",
            callback_data="piarflow:check",
            icon_custom_emoji_id="5841383031272641845",
            style="success"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


async def init_db():
    global CHANNELS, ORDER_CHANNELS
    await init_own_sponsors_db()
    async with connect_db() as db:
        await db.execute("PRAGMA journal_mode=WAL")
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
            sponsors_not_counted INTEGER DEFAULT 0,
            own_unsubscribed INTEGER DEFAULT 0,
            own_returned INTEGER DEFAULT 0,
            own_reward_given INTEGER DEFAULT 0,
            own_subscribed_at INTEGER DEFAULT 0,
            own_24h_completed INTEGER DEFAULT 0,
            own_total INTEGER DEFAULT 0,
            own_counted_links TEXT DEFAULT '[]',
            time_sponsors TEXT,
            unsubscribed_links TEXT DEFAULT '[]',
            sponsor_message_id INTEGER DEFAULT NULL,
            sponsor_action TEXT DEFAULT NULL,
            ref_notifications_enabled INTEGER DEFAULT 1,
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
            active_message_id INTEGER DEFAULT 0,
            sponsor_statuses TEXT DEFAULT '{}',
            activity_bonus_claimed INTEGER DEFAULT 0,
            activity_bonus_max_claimed INTEGER DEFAULT 0,
            activity_streak INTEGER DEFAULT 0
        )
        """)

        # Добавляем колонки для статистики активности, если их нет
        try:
            await db.execute("ALTER TABLE users ADD COLUMN activity_bonus_claimed INTEGER DEFAULT 0")
        except:
            pass  # Колонка уже существует

        try:
            await db.execute("ALTER TABLE users ADD COLUMN activity_streak INTEGER DEFAULT 0")
        except:
            pass  # Колонка уже существует

        try:
            await db.execute("ALTER TABLE users ADD COLUMN activity_bonus_max_claimed INTEGER DEFAULT 0")
        except:
            pass  # Колонка уже существует

        # Миграция: добавляем ref_notifications_enabled если его нет
        cur = await db.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in await cur.fetchall()]
        if 'ref_notifications_enabled' not in columns:
            await db.execute('ALTER TABLE users ADD COLUMN ref_notifications_enabled INTEGER DEFAULT 1')
        for col in ("activity_bonus_active", "ref_earned", "completed_count"):
            if col not in columns:
                try:
                    await db.execute(f'ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0')
                except Exception:
                    pass

        # Миграция: валюта отображения (stars/usdt). NULL = не выбрана -> онбординг-пикер.
        # Существующие юзеры получают 'stars' один раз при добавлении колонки.
        if 'currency' not in columns:
            await db.execute('ALTER TABLE users ADD COLUMN currency TEXT')
            await db.execute("UPDATE users SET currency = 'stars' WHERE currency IS NULL")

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
            await db.execute('ALTER TABLE users ADD COLUMN active_msg_id INTEGER DEFAULT 0')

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
                await db.execute("UPDATE own_subscription_history SET created_at = timestamp WHERE created_at = 0 AND timestamp != 0")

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
        CREATE TABLE IF NOT EXISTS mining_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            start_ts INTEGER NOT NULL,
            end_ts INTEGER NOT NULL,
            base_speed REAL NOT NULL,
            active_refs INTEGER DEFAULT 0,
            x2_active INTEGER DEFAULT 0,
            mined_stars REAL DEFAULT 0,
            mining_seconds INTEGER DEFAULT 0,
            UNIQUE(user_id, start_ts)
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS daily_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at INTEGER,
            user_id INTEGER,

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
            created_at INTEGER DEFAULT 0,
            link TEXT DEFAULT '',
            task_id INTEGER DEFAULT 0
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
        # Миграция: колонка task_id (для универсальной системы заданий)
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

        await db.execute("""
        INSERT OR IGNORE INTO ads_stats(id)
        VALUES (1)
        """)

        await db.commit()

        # Надёжное добавление колонок через PRAGMA
        cur = await db.execute("PRAGMA table_info(users)")
        existing_cols = {row[1] for row in await cur.fetchall()}
        needed_cols = {
            "sponsor_subscribed_at": "TEXT DEFAULT '{}'",
            "sponsor_statuses": "TEXT DEFAULT '{}'",
            "sponsor_penalty_notified": "INTEGER DEFAULT 0",
            "activity_bonus_claimed": "INTEGER DEFAULT 0",
            "activity_bonus_max_claimed": "INTEGER DEFAULT 0",
            "activity_bonus_was_removed": "INTEGER DEFAULT 0",
            "no_sponsors_flag": "INTEGER DEFAULT 0",
            "activity_streak": "INTEGER DEFAULT 0",
            "activity_streak_date": "TEXT DEFAULT ''",
            "profile_bonus_enabled": "INTEGER DEFAULT 0",
            "profile_bonus_available_ts": "INTEGER DEFAULT 0",
            "profile_bonus_returned": "INTEGER DEFAULT 0",
            "profile_bonus_was_removed": "INTEGER DEFAULT 0",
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
        }
        for col_name, col_def in needed_cols.items():
            if col_name not in existing_cols:
                try:
                    await db.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")
                except Exception:
                    pass
        # Бонус за активность: activity_bonus_max_claimed = максимальная серия,
        # на которой пользователь реально забирал бонус. Бэкфилл из текущей серии
        # для тех, кто уже получил бонус сегодня.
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

        # Таблица для трекинга истории подписок на own каналы
        await db.execute('''
            CREATE TABLE IF NOT EXISTS own_subscription_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                task_id INTEGER DEFAULT 0,
                channel_id INTEGER DEFAULT 0,
                action TEXT NOT NULL,
                timestamp INTEGER DEFAULT 0,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            )
        ''')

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

        # Колонка времени активации промокода (для топа «Заработано» по периодам)
        cur = await db.execute("PRAGMA table_info(used_promo_codes)")
        existing_used_cols = {row[1] for row in await cur.fetchall()}
        if "used_at" not in existing_used_cols:
            try:
                await db.execute("ALTER TABLE used_promo_codes ADD COLUMN used_at TEXT DEFAULT NULL")
            except Exception:
                pass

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


async def add_to_queue(payload: dict):
    async with connect_db() as db:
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


def create_withdraw_method_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Звезды", callback_data="withdraw_stars",
                              icon_custom_emoji_id="5954135079662916434")],
        [
            InlineKeyboardButton(text="CryptoBot", callback_data="cryptobot_withdraw",
                                 icon_custom_emoji_id="5361914370068613491"),
            InlineKeyboardButton(text="xRocket", callback_data="xrocket_withdraw",
                                 icon_custom_emoji_id="5415897719522744378"),
        ],
        [InlineKeyboardButton(text="Назад", callback_data="back_to_main",
                              icon_custom_emoji_id="5258236805890710909")],
    ])


def create_back_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="⬅️ Назад", callback_data="back")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def create_close_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="Закрыть", callback_data="close", icon_custom_emoji_id="5210952531676504517")
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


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


def format_duration(seconds: int) -> str:
    """Преобразует секунды в строку формата ЧЧ:ММ:СС"""
    if seconds <= 0:
        return "00:00:00"

    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    # Если часов больше 24, можно выводить дни, но пока ограничимся часами
    return f"{int(hours):02d}:{int(minutes):02d}:{int(secs):02d}"


USD_PER_STAR = float(os.getenv("USD_PER_STAR", "0.015"))
CUR_ICON = {"stars": "5463289097336405244", "usdt": "5406841020769936275"}
USDT_EMOJI = '<tg-emoji emoji-id="5406841020769936275">💎</tg-emoji>'


def fmt_usd(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return f"{s} {USDT_EMOJI}"


def fmt_money(v, cur: str) -> str:
    """Сумма в звёздах -> строка в валюте юзера."""
    v = v or 0
    if cur == "usdt":
        return fmt_usd(v * USD_PER_STAR)
    return f"{v:.4f} {EMOJI['stars']}"


def fmt_money_int(v, cur: str) -> str:
    """То же для целых сумм (баланс без дробной части)."""
    v = v or 0
    if cur == "usdt":
        return fmt_usd(v * USD_PER_STAR)
    return f"{int(v)} {EMOJI['stars']}"


def fmt_speed_str(v, cur: str) -> str:
    """Скорость звёзд/час -> строка в валюте юзера."""
    v = v or 0
    if cur == "usdt":
        return f"{fmt_usd(v * USD_PER_STAR)}/час"
    return f"{v:.1f} {EMOJI['stars']}/час"


def fmt_ref_bonus(cur: str) -> str:
    """Строка реф-бонуса '+0.1⭐/час' в валюте юзера."""
    if cur == "usdt":
        return f"+ {fmt_usd(0.1 * USD_PER_STAR)}/час"
    return f"+ 0.1 {EMOJI['stars']}/час"


async def user_currency(user_id: int) -> str:
    async with connect_db() as db:
        cur = await db.execute("SELECT currency FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
    return row[0] if row and row[0] in ("stars", "usdt") else "stars"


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

    async with connect_db() as db:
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
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT balance, speed, referals, is_active, mine_end_ts, active_message_id, currency FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cur.fetchone()

    if not row:
        return

    balance, base_speed, total_referals, is_active, end_timestamp, saved_message_id, currency = row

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

    # Новый юзер без выбранной валюты — показываем пикер до главного меню.
    # Старое сообщение пикера удалится через saved_message_id при следующем /start.
    if currency is None:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="Звезды",
                callback_data="set_currency_stars",
                icon_custom_emoji_id=CUR_ICON["stars"]
            ),
            InlineKeyboardButton(
                text="USDT",
                callback_data="set_currency_usdt",
                icon_custom_emoji_id=CUR_ICON["usdt"]
            ),
        ]])
        sent = await message.answer(
            "<b><tg-emoji emoji-id=\"4981394750272701660\">💱</tg-emoji> Выберите желаемую валюту</b>\n\n"
            "<tg-emoji emoji-id=\"5258503720928288433\">⚙️</tg-emoji> <code>Позже можно сменить в настройках</code>",
            parse_mode="HTML",
            reply_markup=kb
        )
        async with connect_db() as db:
            await db.execute(
                "UPDATE users SET active_message_id = ? WHERE user_id = ?",
                (sent.message_id, user_id)
            )
            await db.commit()
        return

    ucur = currency or "stars"

    # Проверяем реальное наличие времени
    actually_active = is_active == 1 and now < end_timestamp

    if actually_active:
        remaining_seconds = max(0, end_timestamp - now)

        # Считаем ТОЛЬКО активных рефералов, исключая самого юзера (защита от self-ref)
        async with connect_db() as db:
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

        async with connect_db() as db:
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
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_display_speed, ucur)}\n"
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
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_display_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n<blockquote>+ 15 минут к работе майнинга\n{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
            )
            keyboard = create_start_keyboard(is_active=True)

        sent_message = await message.answer(
            text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

        new_message_id = sent_message.message_id
        async with connect_db() as db:
            await db.execute("UPDATE users SET active_message_id = ? WHERE user_id = ?", (new_message_id, user_id))
            await db.commit()

    else:
        # Для неактивного состояния тоже считаем только активных рефов
        async with connect_db() as db:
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

            cur = await db.execute(
                "SELECT speed_x2_until FROM users WHERE user_id = ?",
                (user_id,)
            )
            x2_row = await cur.fetchone()
            speed_x2_until = x2_row[0] if x2_row else 0

        # Скорость с бонусом за рефералов и Х2 (согласовано с остальными экранами)
        current_display_speed = base_speed + user_active_refs * 0.1
        if speed_x2_until and now < speed_x2_until:
            current_display_speed *= 2

        caption = (
            f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
            f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_display_speed, ucur)}\n"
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
        async with connect_db() as db:
            await db.execute("UPDATE users SET active_message_id = ? WHERE user_id = ?", (new_message_id, user_id))
            await db.commit()


@dp.callback_query(F.data.in_({"set_currency_stars", "set_currency_usdt"}))
async def set_currency_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    ucur = "usdt" if callback.data == "set_currency_usdt" else "stars"
    await callback.answer()

    async with connect_db() as db:
        await db.execute("UPDATE users SET currency = ? WHERE user_id = ?", (ucur, user_id))
        await db.commit()
        cur = await db.execute(
            "SELECT balance, speed FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        cur = await db.execute(
            "SELECT COUNT(*) FROM users WHERE referrer_id = ? AND is_active = 1 AND user_id != ?",
            (user_id, user_id))
        active_refs = (await cur.fetchone())[0]

    balance, base_speed = row if row else (0.0, 1.0)
    display_speed = base_speed + active_refs * 0.1

    text = (
        f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
        f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
        f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(display_speed, ucur)}\n"
        f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
        f"<blockquote><i>Нажмите {EMOJI['napravo']} «Запустить майнер» чтобы начать майнить</i></blockquote></b>"
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Запустить майнер", callback_data="start_miner", style='success',
                              icon_custom_emoji_id="5325872507759124625")]
    ])
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        sent = await callback.message.answer(text, parse_mode="HTML", reply_markup=keyboard)
        async with connect_db() as db:
            await db.execute("UPDATE users SET active_message_id = ? WHERE user_id = ?",
                             (sent.message_id, user_id))
            await db.commit()
        return
    async with connect_db() as db:
        await db.execute("UPDATE users SET active_message_id = ? WHERE user_id = ?",
                         (callback.message.message_id, user_id))
        await db.commit()


blocked_by_sponsors = False

WEBHOOK_BASE_URL = os.getenv("WEBHOOK_BASE_URL", "https://plastic-mantra-bunkbed.ngrok-free.dev")
PIARFLOW_BOT_ID = int(os.getenv("PIARFLOW_BOT_ID_MINER", "8660441666"))

# SponsorIntegration instance
sponsor_integration = SponsorIntegration(
    bot_name="miner",
    webhook_base_url=WEBHOOK_BASE_URL,
    piarflow_bot_id=PIARFLOW_BOT_ID,
    proxy=PROXY_URL
)


async def on_startup():
    # Initialize sponsor integration
    await sponsor_integration.startup()

    asyncio.create_task(mining_loop())
    asyncio.create_task(run_weekly_top_prize_miner())

    async def own_sponsors_reload_loop():
        # Свежий кеш спонсоров: другой бот мог изменить общую БД
        while True:
            await asyncio.sleep(60)
            await load_own_sponsors()

    asyncio.create_task(own_sponsors_reload_loop())
    print("Mining loop started")


async def on_shutdown(dispatcher: Dispatcher):
    await sponsor_integration.shutdown()
    print("Bot stopped")


# ========== SPONSORS INTEGRATION REPLACEMENTS ==========
# piarflow_request removed - use sponsor_integration instead

async def check_piarflow_subscriptions(user_id: int, links: list) -> list:
    """Wrapper for backward compatibility - use sponsor_integration instead."""
    if not links:
        return []
    statuses = await sponsor_integration.check_user_subscriptions(user_id, links)
    return [{"link": url, "status": status} for url, status in statuses.items()]


SPONSOR_HOLD_SECONDS = 86400
SPONSOR_PENALTY_CHECK_INTERVAL = 30
OWN_CHANNELS_PENALTY_KEY = "__own_channels__"
OWN_ORDER_REWARD_SECONDS = 900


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
    """Схемы общих БД own_sponsors.db + own_orders.db (ядро)."""
    await own_core.init_dbs()


async def init_own_orders():
    """Схема own_orders.db — в own_core.init_dbs()."""
    await own_core.init_dbs()

async def load_own_sponsors():
    """Перечитывает own-спонсоров + заказы из общих БД в кеш CHANNELS + ORDER_CHANNELS (ядро)."""
    global CHANNELS, ORDER_CHANNELS
    CHANNELS, ORDER_CHANNELS = await own_core.load_all(BOT_NAME)


async def check_own_channels_subscription(bot: Bot, user_id: int) -> tuple[bool, int]:
    """Проверяет подписку на ВСЕ OWN-каналы (check=True и валидный chat_id) — ядро."""
    ok, unsub, checked = await own_core.check_subscriptions_detail(bot, user_id, CHANNELS)
    if checked:
        await own_core.record_subs(BOT_NAME, user_id, checked, unsub)
    return ok, len(unsub)


async def get_unsubscribed_own_channels(bot: Bot, user_id: int) -> list:
    """OWN-каналы, на которые юзер НЕ подписан (ядро; ошибки проверки не показываем)."""
    return await own_core.get_unsubscribed(bot, user_id, CHANNELS)


async def own_channel_buttons(bot: Bot, user_id: int) -> list:
    """Свои каналы для клавиатуры.
    Закрытый канал (check=False — отписку нельзя отследить) всегда показывается
    вместе с проверяемыми каналами, но только пока есть неподписанный проверяемый канал."""
    buttons = []
    trackable_unsubscribed = False
    for ch in CHANNELS:
        if not ch.get("check", True) or not _is_own_channel_id(ch.get("chat_id")):
            continue
        if await is_subscribed_one(bot, user_id, ch["chat_id"]):
            continue
        trackable_unsubscribed = True
        buttons.append(ch)
    if trackable_unsubscribed:
        for ch in CHANNELS:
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
    но только если все проверяемые (check=True) каналы подписаны — как в own_channel_buttons.
    Учитывает task_id/target лимиты через get_available_own_channels."""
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
    """Фон пула заказов (ядро): подтверждение/освобождение холдов + перечитка кеша."""
    while True:
        try:
            now = int(time.time())
            for uid in await own_core.held_user_ids():
                await process_order_holds(bot, uid, now)
                await asyncio.sleep(0.05)
            await load_own_sponsors()
        except Exception:
            logger.exception("own_orders_loop failed")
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
            
            # Проверяем лимиты по task_id для каждого канала
            added_count = 0
            subscribed_at = row[2] or 0
            event_ts = subscribed_at if subscribed_at > 0 else int(time.time())
            
            for ch_id in new:
                # Находим task_id и target для этого канала
                task_id = 0
                target = 0
                for ch in CHANNELS:
                    if ch["chat_id"] == ch_id:
                        task_id = ch.get("task_id", 0)
                        target = ch.get("target", 0)
                        break
                
                # Если нет task_id или target - считаем как раньше (без лимита)
                if task_id == 0 or target == 0:
                    added_count += 1
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, link, type, action, created_at, task_id) VALUES (?, ?, 'own', 'completed', ?, ?)",
                        (user_id, ch_id, event_ts, task_id)
                    )
                    continue
                
                # Проверяем текущее количество подписок для этого task_id
                cur_task = await db.execute(
                    "SELECT COUNT(*) FROM subscription_stats WHERE user_id=? AND task_id=? AND action='completed'",
                    (user_id, task_id)
                )
                current_count = (await cur_task.fetchone())[0] or 0
                
                # Если лимит не достигнут - добавляем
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


async def award_own_channels_reward_miner(bot: Bot, user_id: int) -> int:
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
    bonus = own_count * 900
    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET own_reward_given=1, own_subscribed_at=?, own_active=? WHERE user_id=?",
            (int(time.time()), own_count, user_id)
        )
        await db.commit()
    return bonus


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
            
            # Если нет task_id или target - канал всегда доступен
            if task_id == 0 or target == 0:
                available.append(ch)
                continue
            
            # Проверяем сколько подписок уже выполнено для этого task_id
            cur = await db.execute(
                "SELECT COUNT(*) FROM subscription_stats WHERE user_id=? AND task_id=? AND action='completed'",
                (user_id, task_id)
            )
            current_count = (await cur.fetchone())[0] or 0
            
            # Если лимит не достигнут - канал доступен
            if current_count < target:
                available.append(ch)
    
    return available


def extract_links_by_status(sponsors_data: list, statuses: set) -> list:
    return list(dict.fromkeys(
        s["link"] for s in sponsors_data
        if s.get("link") and s.get("status") in statuses
    ))


def render_subscription_stats(
        pf_total=0,
        pf_active=0,
        pf_completed=0,
        pf_not_counted=0,
        pf_unsub=0,
        pf_returned=0,
        own_total=0,
        own_active=0,
        own_24h_completed=0,
        own_not_counted=0,
        own_unsub=0,
        own_returned=0,
        pf_unsub_free=0,
        pf_active_subscribed=0,
        pf_active_not_counted=0,
        show_penalty=True,
        block="both",
) -> str:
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
        f"  └─ выполнено: {own_24h_completed}\n"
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


async def format_subscription_stats_block_async(bot, user_id: int) -> str:
    # Подписки на спонсоров всех сервисов из sponsors.db (own не считается)
    st = await user_sponsor_stats("miner", user_id)

    # Сайд-эффект: актуализируем users.own_active и события own-подписок
    # (нужно для доступа/штрафов по обязательным каналам).
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT own_24h_completed, own_active FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
    own_24h_completed = row[0] if row else 0
    own_active_db = row[1] if row else 0
    try:
        subscribed = await own_subscribed_channel_ids(bot, user_id)
        await count_new_own_subscriptions(bot, user_id, subscribed)
    except Exception:
        subscribed = set()
    if own_24h_completed:
        # Заказы входят в own_active только если юзер реально подписан;
        # при пустом наборе (сбой проверки) сохраняем прежнее поведение.
        available_channels = await get_available_own_channels(user_id)
        own_active = len(subscribed) if subscribed else len(available_channels)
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
    # Показываем все каналы, от которых отписался (свои + PiarFlow) + новых спонсоров
    keyboard, _, _ = await build_penalty_keyboard(bot, user_id)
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


def _linkni_buttons():
    return [InlineKeyboardButton(
        text="Кликни", url=u,
        icon_custom_emoji_id=emoji_id('sub_click'))
        for u in sponsor_linkni.links_for_bot(BOT_NAME)]


async def linkni_check_and_grant(user_id: int, now: int) -> int:
    """Linkni: каждое новое subscribed-событие = +15 минут (дедуп по subscription_stats)."""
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
    await add_mining_bonus(user_id, len(new_events) * 900, now)
    async with connect_db() as db:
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


async def sponsors_keyboard(sponsors, user_id):
    keyboard = []
    current_row = []

    # Собираем кнопки спонсоров по 2 штуки в ряд
    for sponsor in sponsors:
        # Sponsor is now a Sponsor dataclass, not dict
        link = sponsor.url if hasattr(sponsor, 'url') else sponsor.get('link', '')
        button = InlineKeyboardButton(
            text="Кликни",
            url=link, icon_custom_emoji_id="5274008024585871702"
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
        callback_data="piarflow:check", icon_custom_emoji_id="5206607081334906820", style='success'
    )

    keyboard.append([check_button])

    # Linkni показы — для статистики «Выдано»
    for u in sponsor_linkni.links_for_bot(BOT_NAME):
        try:
            await sponsors_core_db.record_shown(BOT_NAME, user_id, "linkni", u, "list")
        except Exception:
            pass

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


async def combined_sponsors_kb(bot: Bot, user_id: int, new_sponsors):
    """Build PR Flow sponsors keyboard (ONLY PiarFlow sponsors, no OWN)"""
    buttons = []

    for sponsor in new_sponsors:
        # Sponsor is now a Sponsor dataclass, not dict
        link = sponsor.url if hasattr(sponsor, 'url') else sponsor.get('link', '')
        buttons.append(InlineKeyboardButton(
            text="Кликни",
            url=link, icon_custom_emoji_id=emoji_id('sub_click')
        ))

    # NO OWN channels in PR Flow keyboard - they are in mandatory subscription gate
    # Linkni-кнопки — в конце списка, в общем ряду по 2
    buttons.extend(_linkni_buttons())
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]

    rows.append([InlineKeyboardButton(
        text="Проверить",
        callback_data="piarflow:check", icon_custom_emoji_id=emoji_id('check_btn'), style='success'
    )])

    # Linkni показы — для статистики «Выдано»
    for u in sponsor_linkni.links_for_bot(BOT_NAME):
        try:
            await sponsors_core_db.record_shown(BOT_NAME, user_id, "linkni", u, "list")
        except Exception:
            pass

    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "check_miner_sub")
async def check_miner_sub_callback(callback: CallbackQuery):
    """Проверка обязательной подписки для майнера"""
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
                row = [InlineKeyboardButton(text=ch["name"], url=ch["url"], icon_custom_emoji_id=emoji_id('sub_click')) for ch in unsubscribed[i:i + 2]]
                kb.row(*row)
            kb.row(InlineKeyboardButton(text="Проверить", callback_data="check_miner_sub", icon_custom_emoji_id=emoji_id('check_btn'), style="success"))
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
    
    # Call start_miner logic directly with the real callback to avoid fake callback issues
    await callback.answer()
    await start_miner(callback)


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
    finally:
        _release_check(user_id)


async def check_channels_background(
        user_id,
        chat_id,
        message_id,
        bot,
        callback,
        action="x2"
):
    ucur = await user_currency(user_id)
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
            # Получаем active_message_id и редактируем главное сообщение майнера
            async with connect_db() as db:
                cur = await db.execute("SELECT active_message_id FROM users WHERE user_id = ?", (user_id,))
                row = await cur.fetchone()
                active_msg_id = row[0] if row else None
            if active_msg_id:
                try:
                    # Получаем данные майнера
                    cur = await db.execute("""
                        SELECT balance, speed, mine_end_ts, speed_x2_until
                        FROM users WHERE user_id = ?
                    """, (user_id,))
                    row = await cur.fetchone()
                    if row:
                        balance, base_speed, end_timestamp, speed_x2_until = row
                        now = int(time.time())
                        cur = await db.execute("""
                            SELECT COUNT(*) FROM users
                            WHERE referrer_id = ? AND is_active = 1 AND user_id != ?
                        """, (user_id, user_id))
                        user_active_refs = (await cur.fetchone())[0]
                        remaining_seconds = max(0, end_timestamp - now)
                        current_display_speed = base_speed + user_active_refs * 0.1
                        if now < speed_x2_until:
                            current_display_speed *= 2
                        if remaining_seconds > 0:
                            text = (
                                f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
                                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_display_speed, ucur)}\n"
                                f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining_seconds)}</code>\n"
                                f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
                                f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
                                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
                                f"{EMOJI['podarok1']} Бонусы за реферала:\n"
                                f"<blockquote>+ 15 минут к работе майнинга\n"
                                f"{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
                            )
                            keyboard = create_start_keyboard(is_active=True)
                        else:
                            text = (
                                f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_display_speed, ucur)}\n"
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
                        await bot.edit_message_text(
                            text,
                            chat_id=chat_id,
                            message_id=active_msg_id,
                            parse_mode="HTML",
                            reply_markup=keyboard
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

        if action == "x2":
            reason = "для получения Х2 скорости!"
        elif action == "start":
            reason = "для запуска майнера!"
        else:
            reason = "для продолжения работы"

        try:
            if await has_active_penalty(user_id):
                # Штраф активен и пользователь ещё не подписался — оставляем штрафное сообщение
                text = f"<b>{PENALTY_STOP_TEXT.format(krest=EMOJI['krest'], miner=EMOJI['miner'], speed=EMOJI['speed'], cat=EMOJI['cat'])}</b>"
                kb, _, _, _ = await build_penalty_keyboard(bot, user_id)
                await bot.edit_message_text(
                    text,
                    chat_id=chat_id,
                    message_id=message_id,
                    parse_mode="HTML",
                    reply_markup=kb
                )
            else:
                _, own_unsub_n = await check_own_channels_subscription(bot, user_id)
            await bot.edit_message_text(
                f"<b>{EMOJI['cat']} Подпишись на спонсоров {reason}\n\n"
                f"{EMOJI['time']} +15 минут за спонсора "
                f"(<code>{len(CHANNELS)} × 15 = {len(CHANNELS) * 15}</code> минут)\n\n"
                f"{EMOJI['voskl']} Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</b>",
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

    async with connect_db() as db:
        # sponsor_checked_until здесь НЕ трогаем: 7 дней без авто-проверки PiarFlow после
        # проверки своих каналов блокировало начисления pending-спонсоров (ручная проверка
        # по этому полю не гейтится, но авто-проверка — гейтится).
        await db.execute("""
            UPDATE users
            SET
                sponsor_channels = ?,
                is_active = 1
            WHERE user_id = ?
        """, (
            json.dumps(channels),
            user_id
        ))

        await db.commit()

    # Свои каналы снова подписаны — снимаем свою часть штрафа
    await clear_own_channel_penalty(user_id)

    async with connect_db() as db:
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

    async with connect_db() as db:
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
            f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
            f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_display_speed, ucur)}\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining_seconds)}</code>\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\n"
            f"<blockquote>+ 15 минут к работе майнинга\n"
            f"{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )

        keyboard = create_start_keyboard(is_active=True)

    else:
        text = (
            f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
            f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_display_speed, ucur)}\n"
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
    else:
        # Если нет active_message_id, редактируем сообщение с лоадером
        try:
            await bot.edit_message_text(
                text,
                chat_id=chat_id,
                message_id=message_id,
                parse_mode="HTML",
                reply_markup=keyboard
            )
        except Exception:
            pass

    await asyncio.sleep(0.3)


async def get_user_miner_data(user_id: int, now: int):
    """Единая функция получения данных майнера для отображения."""
    async with connect_db() as db:
        cur = await db.execute("""
            SELECT balance, speed, mine_end_ts, speed_x2_until FROM users WHERE user_id = ?
        """, (user_id,))
        row = await cur.fetchone()
        if not row:
            return None
        balance, base_speed, end_ts, x2_until = row
        cur = await db.execute("""
            SELECT COUNT(*) FROM users WHERE referrer_id = ? AND is_active = 1 AND user_id != ?
        """, (user_id, user_id))
        active_refs = (await cur.fetchone())[0]
    return balance, float(base_speed), end_ts, x2_until, active_refs


async def format_miner_message(user_id: int, now: int, balance=None, base_speed=None, end_ts=None, x2_until=None,
                               active_refs=None):
    """Форматирует сообщение майнера (активен/остановлен)."""
    ucur = await user_currency(user_id)
    if balance is None:
        data = await get_user_miner_data(user_id, now)
        if not data:
            return "Ошибка.", None
        balance, base_speed, end_ts, x2_until, active_refs = data
    current_speed = base_speed + active_refs * 0.1
    if now < (x2_until or 0):
        current_speed *= 2
    remaining = max(0, (end_ts or 0) - now)
    if remaining > 0:
        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
            f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\n"
            f"<blockquote>+ 15 минут к работе майнинга\n{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )
        is_active = True
    else:
        text = (
            f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
            f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
            f"<blockquote><i>Срок действия майнера истек. Нажмите «Запустить майнер» снова.</i></blockquote></b>"
        )
        is_active = False
    return text, is_active


async def check_sponsors_background(user_id, chat_id, message_id, bot, callback=None, silent=False):
    ucur = await user_currency(user_id)
    try:
        now = int(time.time())
        async with connect_db() as db:
            cur = await db.execute("""
                SELECT active_message_id, pending_sponsor_links, sponsor_links,
                       unsubscribed_links, sponsor_subscribed_at, sponsors_completed_links,
                       sponsor_action, bonus_mining_seconds, referrer_id, sponsor_statuses,
                       sponsor_penalty_notified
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
            referrer_id = row[8]
            statuses_stored = parse_json_dict(row[9])
            had_penalty = bool(row[10]) or bool(old_unsubscribed_links)
        else:
            active_message_id = message_id
            pending_links = [];
            old_active_links = [];
            old_unsubscribed_links = []
            completed_links = [];
            statuses_stored = {}
            subscribed_at = {};
            action = None;
            bonus_seconds = 0
            referrer_id = None
            had_penalty = False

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
        # Own-каналы больше не в штрафах — только PiarFlow
        pf_unsub_links = [l for l in old_unsubscribed_links if l != OWN_CHANNELS_PENALTY_KEY]
        # not_counted-линки мертвы (сервис отказал в зачёте) — не проверяем и не показываем
        all_links = [l for l in dict.fromkeys(pending_links + old_active_links + pf_unsub_links)
                     if statuses_stored.get(l) != "not_counted"]

        # Свежий список спонсоров у PIARFlow НЕ тянем: выдача линков происходит только в
        # явных точках (старт/x2/игры/штрафная клавиатура). Проверка работает по тому, что уже
        # выдано в БД — иначе спонсоры «появляются ниоткуда» без визита к ним.
        status_map = await sponsor_integration.check_user_subscriptions(user_id, all_links) if all_links else {}

        subscribed_links = [l for l in all_links if status_map.get(l) == "subscribed"]
        not_counted_links = [l for l in all_links if status_map.get(l) == "not_counted"]

        def _cur_status(l):
            # актуальный статус из API, иначе последний известный из БД
            return status_map.get(l, statuses_stored.get(l))

        # Оставшиеся — только те, у кого явно нет подписки/выполнения.
        # Линки без статуса из API не блокируют экран (скрыты, остаются в pending).
        remaining_links = [l for l in all_links if _cur_status(l) not in ("subscribed", "completed")]
        # Для клавиатуры: убираем not_counted (юзер уже подписан, просто не засчитывается)
        display_links = [l for l in remaining_links
                         if _cur_status(l) is not None and _cur_status(l) != "not_counted"]
        # Линки без статуса из API: остаются в pending до следующей проверки, но экран не блокируют
        unknown_pending = [l for l in remaining_links if _cur_status(l) is None]

        if not my_ok or not order_ok:
            if await has_active_penalty(user_id) or not order_ok:
                if not order_ok:
                    # Фиксируем штраф по заказу сразу: блокировка игр/майнера идёт по notified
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
                text = f"<b>{PENALTY_STOP_TEXT.format(krest=EMOJI['krest'], miner=EMOJI['miner'], speed=EMOJI['speed'], cat=EMOJI['cat'])}</b>"
                kb, _, _, _ = await build_penalty_keyboard(bot, user_id)
                if not silent:
                    await bot.edit_message_text(
                        text,
                        chat_id=chat_id, message_id=message_id, parse_mode="HTML",
                        reply_markup=kb)
                if callback:
                    await callback.answer()
                return
            if action == "x2":
                text = (
                    f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!\n\n"
                    f"{EMOJI['voskl']} Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</b>"
                )
            else:
                total_minutes = len(CHANNELS) * 15
                text = (
                    f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!\n\n"
                    f"{EMOJI['time']} +15 минут за спонсора (<code>{len(CHANNELS)} × 15 = {total_minutes}</code> минут)\n\n"
                    f"{EMOJI['voskl']} Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</b>"
                )
            if not silent:
                await bot.edit_message_text(
                    text,
                    chat_id=chat_id, message_id=message_id, parse_mode="HTML",
                    reply_markup=await sub_check_kb(bot, user_id))
            if callback:
                await callback.answer()
            return

        old_set = set(old_active_links)
        old_unsub_set = set(old_unsubscribed_links)
        completed_set = set(completed_links)

        def _never_confirmed(l):
            # вечная история: в счёт идём один раз на каждого спонсора
            return l not in old_set and l not in completed_set and l not in statuses_stored

        first_time = list(
            dict.fromkeys([l for l in subscribed_links if _never_confirmed(l) and l not in old_unsub_set]))
        new_notc = list(dict.fromkeys([l for l in not_counted_links if _never_confirmed(l) and l not in old_unsub_set]))
        # Переход not_counted → subscribed: подписка подтверждена с задержкой — награда положена
        promoted = list(dict.fromkeys([l for l in subscribed_links
                                       if statuses_stored.get(l) == "not_counted" and l not in old_unsub_set]))
        returned = [l for l in subscribed_links if l in old_unsub_set]
        # Возвращение после free-unsub / штрафа (последний известный статус unsubscribed)
        returned += [l for l in subscribed_links
                     if statuses_stored.get(l) == "unsubscribed" and l not in returned]
        # Свои каналы снова подписаны (сюда мы дошли только при my_ok) — учитываем в восстановлении
        if OWN_CHANNELS_PENALTY_KEY in old_unsub_set:
            returned.append(OWN_CHANNELS_PENALTY_KEY)
        own_returned_n = len([l for l in returned if l == OWN_CHANNELS_PENALTY_KEY])
        for l in subscribed_links:
            if l in returned or l not in old_set or l in promoted:
                subscribed_at[l] = now
        
        # Записываем возврат own каналов в историю
        if own_returned_n > 0:
            async with connect_db() as db:
                for ch in CHANNELS:
                    task_id = ch.get("task_id", 0)
                    await db.execute(
                        "INSERT OR REPLACE INTO own_subscription_history (task_id, user_id, channel_id, action, created_at) VALUES (?, ?, ?, 'resubscribed', ?)",
                        (task_id, user_id, ch["chat_id"], now)
                    )
                await db.commit()

        # Единый словарь статусов после проверки (один источник правды для обеих веток)
        statuses_new = dict(statuses_stored)
        for l in first_time:
            statuses_new[l] = "subscribed"
        for l in promoted:
            statuses_new[l] = "subscribed"
        for l in new_notc:
            statuses_new[l] = "not_counted"
        for l in returned:
            if l != OWN_CHANNELS_PENALTY_KEY:
                statuses_new[l] = "subscribed"

        # Активный список: подтверждённые API + последние известные активные, минус completed.
        # Отписанные (unsubscribed) остаются в списке: только так penalty loop видит их в
        # status_map и снимает штраф при возврате подписки. Free-unsub сюда не попадает —
        # их обработчик уже удалил из sponsor_links.
        all_current = list(dict.fromkeys(
            l for l in (subscribed_links + not_counted_links + old_active_links)
            if statuses_new.get(l) in ("subscribed", "unsubscribed")
        ))

        # ===== НАГРАДА — сразу при подтверждении подписки (как в hearts) =====
        # Ровно один раз на спонсора: first_time (новый) или promoted (not_counted → subscribed).
        # not_counted награду не даёт; returned (переподписка после штрафа) — не даёт.
        # При Х2 НЕ начисляем время за спонсоров — только активируем удвоение скорости.
        # Начисление идёт через add_mining_bonus ДО транзакции записи (свой connect_db внутри).
        grant_seconds = 0
        if action != "x2":
            if first_time or promoted:
                grant_seconds += (len(first_time) + len(promoted)) * 900
            # own каналы НЕ начисляем здесь - они начисляются отдельно через count_new_own_subscriptions
            # и sync_order_holds для заказов, чтобы избежать дублирования
        if grant_seconds:
            await add_mining_bonus(user_id, grant_seconds, now)
        # Linkni: +15 минут за каждую новую подписку (дедуп внутри; на x2 время не начисляем)
        if action != "x2":
            await linkni_check_and_grant(user_id, now)

        # ===== ЕСЛИ ОСТАЛИСЬ НЕПОДПИСАННЫЕ — показать их заново, но статы уже обновить =====
        # Гейтимся по display_links (кликабельные), а не remaining_links: если остались только
        # not_counted (юзер уже подписался, начисление ждёт), ветка не блокирует запуск майнера.
        if display_links:
            # Правила счётчиков одинаковы в обеих ветках (как в hearts):
            # total — новые учтённые линки (не подтверждённые раньше);
            # active — подтверждённые + not_counted + вернувшиеся; active_not_counted — подмножество active.
            sponsors_total_add = len(first_time) + len(new_notc)
            # Новые спонсоры + вернувшиеся после штрафа снова в «реальных подписках»
            sponsors_active_add = (len(first_time) + len(new_notc)
                                   + len([l for l in returned if l != OWN_CHANNELS_PENALTY_KEY]))
            active_notc_delta = len(new_notc) - len(promoted)

            async with connect_db() as db:
                statuses_dict = statuses_new

                # Частичная подписка — не сбрасываем penalty, оставляем unsubscribed_links
                await db.execute("""
                    UPDATE users SET
                        sponsor_links = ?,
                        pending_sponsor_links = ?,
                        unsubscribed_links = ?,
                        sponsor_subscribed_at = ?,
                        sponsor_statuses = ?,
                        sponsor_checked_until = ?,
                        sponsors_total = sponsors_total + ?,
                        sponsors_active = sponsors_active + ?,
                        sponsors_not_counted = sponsors_not_counted + ?,
                        sponsors_active_not_counted = MAX(0, sponsors_active_not_counted + ?),
                        sponsors_returned = sponsors_returned + ?,
                        own_returned = own_returned + ?,
                        own_active = ?
                    WHERE user_id = ?
                """, (
                    json.dumps(all_current, ensure_ascii=False),
                    json.dumps([l for l in remaining_links if _cur_status(l) != "not_counted"], ensure_ascii=False),
                    json.dumps([x for x in old_unsubscribed_links if x not in returned and _cur_status(x) != "not_counted"], ensure_ascii=False),
                    json.dumps(subscribed_at, ensure_ascii=False),
                    json.dumps(statuses_dict, ensure_ascii=False),
                    now + 300,
                    sponsors_total_add,
                    sponsors_active_add,
                    len(new_notc),
                    active_notc_delta,
                    len([l for l in returned if l != OWN_CHANNELS_PENALTY_KEY]),
                    own_returned_n,
                    len(CHANNELS),
                    user_id,
                ))
                if own_returned_n > 0:
                    await db.execute("UPDATE users SET own_subscribed_at=?, own_24h_completed=0 WHERE user_id=?",
                                     (now, user_id))
                # Записываем в subscription_stats каждого нового спонсора
                for link in first_time + promoted:
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'subscribed', ?)",
                        (user_id, link, now)
                    )
                for link in new_notc:
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'not_counted', ?)",
                        (user_id, link, now)
                    )
                for l in [l for l in returned if l != OWN_CHANNELS_PENALTY_KEY]:
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'returned', ?)",
                        (user_id, l, now)
                    )
                for _ in range(own_returned_n):
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'own', 'returned', ?)",
                        (user_id, OWN_CHANNELS_PENALTY_KEY, now)
                    )
                await db.commit()

            remaining_sponsors = [{"link": l} for l in display_links]
            total_minutes = len(display_links) * 15

            if await has_active_penalty(user_id):
                # Штраф активен — оставляем штрафное сообщение, пока не подпишется на всех
                text = f"<b>{PENALTY_STOP_TEXT.format(krest=EMOJI['krest'], miner=EMOJI['miner'], speed=EMOJI['speed'], cat=EMOJI['cat'])}</b>"
            elif action == "x2":
                text = f"<b>{EMOJI['cat']} Подпишитесь на спонсоров, чтобы получить Х2 скорость!\n\n{EMOJI['voskl']} Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</b>"
            else:
                text = f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!\n\n{EMOJI['time']} +15 минут за спонсора (<code>{len(display_links)} × 15 = {total_minutes}</code> минут)\n\n{EMOJI['voskl']} Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</b>"

            if not silent:
                await bot.edit_message_text(
                    text,
                    chat_id=chat_id, message_id=message_id,
                    parse_mode="HTML",
                    reply_markup=await sponsors_keyboard(remaining_sponsors, user_id)
                )
            if callback:
                await callback.answer()
            return

        # ===== ВСЕ ПОДПИСАНЫ — запускаем майнер =====
        all_new = list(dict.fromkeys(first_time + new_notc))
        sponsors_total_add = len(all_new)
        # Новые спонсоры + вернувшиеся после штрафа снова в «реальных подписках»
        sponsors_active_add = len(all_new) + len([l for l in returned if l != OWN_CHANNELS_PENALTY_KEY])
        active_notc_delta = len(new_notc) - len(promoted)

        async with connect_db() as db:
            statuses_dict = statuses_new

            await db.execute("""
                UPDATE users SET sponsor_links = ?, pending_sponsor_links = ?,
                    sponsors_total = sponsors_total + ?, sponsors_active = sponsors_active + ?,
                    sponsors_not_counted = sponsors_not_counted + ?,
                    sponsors_active_not_counted = MAX(0, sponsors_active_not_counted + ?),
                    sponsors_returned = sponsors_returned + ?,
                    own_returned = own_returned + ?,
                    own_active = ?,
                    unsubscribed_links = ?, sponsor_subscribed_at = ?, sponsor_statuses = ?,
                    sponsor_penalty_notified = 0, sponsor_checked_until = ?
                WHERE user_id = ?
            """, (json.dumps(all_current, ensure_ascii=False),
                  json.dumps(unknown_pending, ensure_ascii=False),
                  sponsors_total_add,
                  sponsors_active_add, len(new_notc), active_notc_delta,
                  len([l for l in returned if l != OWN_CHANNELS_PENALTY_KEY]),
                  own_returned_n, len(CHANNELS),
                  json.dumps([x for x in old_unsubscribed_links if x not in returned and _cur_status(x) != "not_counted"], ensure_ascii=False),
                  json.dumps(subscribed_at, ensure_ascii=False), json.dumps(statuses_dict, ensure_ascii=False),
                  now + 300, user_id))
            if own_returned_n > 0:
                await db.execute("UPDATE users SET own_subscribed_at=?, own_24h_completed=0 WHERE user_id=?",
                                 (now, user_id))
            # Записываем в subscription_stats каждого нового спонсора
            for link in first_time + promoted:
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'subscribed', ?)",
                    (user_id, link, now)
                )
            for link in new_notc:
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'not_counted', ?)",
                    (user_id, link, now)
                )
            for l in [l for l in returned if l != OWN_CHANNELS_PENALTY_KEY]:
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'piarflow', 'returned', ?)",
                    (user_id, l, now)
                )
            for _ in range(own_returned_n):
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, link, type, action, created_at) VALUES (?, ?, 'own', 'returned', ?)",
                    (user_id, OWN_CHANNELS_PENALTY_KEY, now)
                )

            # Запуск/продление майнера из накопленного бонусного времени.
            # Награду за подписки начислили выше (add_mining_bonus); здесь только запуск,
            # работающий майнер не останавливаем и не перезаписываем его остаток.
            # Для x2 та же логика: раньше x2 ветка ставила is_active=1 без времени →
            # «МАЙНИНГ АКТИВЕН» с 0 секунд и зависшая кнопка «Продлить».
            started_mining = False
            started_now = False
            cur = await db.execute(
                "SELECT is_active, mine_end_ts, bonus_mining_seconds FROM users WHERE user_id = ?",
                (user_id,))
            act, end_ts, pool = await cur.fetchone()
            act = act or 0
            pool = pool or 0
            if act == 1 and (end_ts or 0) > now:
                # майнер уже работает — время за подписки добавлено в add_mining_bonus,
                # остаток и статусы не трогаем
                started_mining = grant_seconds > 0
            elif pool > 0:
                await db.execute("""
                    UPDATE users SET is_active = 1, last_mine_ts = ?, mine_end_ts = ?,
                        miner_activations = miner_activations + 1,
                        miner_without_sponsors = miner_without_sponsors + ?,
                        bonus_mining_seconds = 0
                    WHERE user_id = ?
                """, (now, now + pool, 0 if grant_seconds > 0 else 1, user_id))
                started_mining = True
                started_now = True
            # иначе: времени нет — is_active НЕ трогаем (авто-проверка не должна
            # останавливать майнер и занулять остаток)
            await db.commit()

        # Бонус +15 минут рефереру за запуск майнера рефералом (начисляется один раз за реферала).
        # INSERT OR IGNORE + rowcount — атомарно: бонус и запись в referral_bonuses в одной
        # транзакции, защита от повторного начисления при двойном нажатии «Проверить».
        ref_bonus_given = False
        if started_mining and action != "x2" and referrer_id and referrer_id != user_id:
            async with connect_db() as db:
                cur = await db.execute(
                    "INSERT OR IGNORE INTO referral_bonuses (referrer_id, referee_id, bonus_type, created_at) VALUES (?,?,'time',?)",
                    (referrer_id, user_id, now)
                )
                if cur.rowcount == 1:
                    cur2 = await db.execute("SELECT is_active, mine_end_ts FROM users WHERE user_id = ?",
                                            (referrer_id,))
                    prow = await cur2.fetchone()
                    if prow:
                        if prow[0] and prow[1] and prow[1] > now:
                            await db.execute("UPDATE users SET mine_end_ts = mine_end_ts + ?, ref_earned = ref_earned + 1, completed_count = completed_count + 1 WHERE user_id = ?",
                                             (900, referrer_id))
                        else:
                            await db.execute(
                                "UPDATE users SET bonus_mining_seconds = bonus_mining_seconds + ?, ref_earned = ref_earned + 1, completed_count = completed_count + 1 WHERE user_id = ?",
                                (900, referrer_id))
                    ref_bonus_given = True
                await db.commit()
            if ref_bonus_given:
                # Проверяем включены ли уведомления
                cur_notif = await db.execute('SELECT ref_notifications_enabled FROM users WHERE user_id = ?', (referrer_id,))
                notif_enabled = (await cur_notif.fetchone())[0] if cur_notif else 1
                if notif_enabled:
                    try:
                        ref_name = "пользователь"
                        try:
                            ref_chat = await bot.get_chat(user_id)
                            ref_name = ref_chat.first_name or ref_chat.username or "пользователь"
                        except Exception:
                            pass
                        ref_ucur = await user_currency(referrer_id)
                        await bot.send_message(referrer_id,
                                               f"<b>{EMOJI['miner']} Ваш реферал <code>{ref_name}</code> запустил майнер!\n\n{EMOJI['podarok1']} Полученные бонусы\n<blockquote> + 15 минут майнинга\n {fmt_ref_bonus(ref_ucur)} скорости</blockquote></b>",
                                               parse_mode="HTML", reply_markup=create_close_keyboard())
                    except:
                        pass

        if action == "x2":
            await activate_x2(user_id)
            async with connect_db() as db:
                await db.execute("UPDATE users SET sponsor_action = NULL WHERE user_id = ?", (user_id,))
                await db.commit()

        # Уведомляем реферера о повторном запуске майнера реферала.
        # Только когда в этом вызове майнер реально (пере)запущен
        # и это не первый запуск (первый закрывает уведомление выше с +15 минут).
        if started_mining and action != "x2" and not ref_bonus_given:
            async with connect_db() as db:
                cur = await db.execute("SELECT referrer_id, is_active, mine_end_ts FROM users WHERE user_id = ?",
                                       (user_id,))
                ref_info = await cur.fetchone()
                referrer_id = ref_info[0] if ref_info else None
                ref_is_active = ref_info[1] if ref_info else 0
                ref_mine_end = ref_info[2] if ref_info else 0
                if referrer_id and referrer_id != user_id and ref_is_active == 1 and ref_mine_end > now:
                    await db.execute("UPDATE users SET ref_earned = ref_earned + 1 WHERE user_id = ?", (referrer_id,))
                    await db.commit()
                    # Проверяем включены ли уведомления
                    cur_notif = await db.execute('SELECT ref_notifications_enabled FROM users WHERE user_id = ?', (referrer_id,))
                    notif_enabled = (await cur_notif.fetchone())[0] if cur_notif else 1
                    if notif_enabled:
                        try:
                            ref_name = "пользователь"
                            try:
                                ref_chat = await bot.get_chat(user_id)
                                ref_name = ref_chat.first_name or ref_chat.username or "пользователь"
                            except Exception:
                                pass
                            ref_ucur = await user_currency(referrer_id)
                            await bot.send_message(referrer_id,
                                                   f"<b>{EMOJI['miner']} Ваш реферал <code>{ref_name}</code> продлил майнер!\n\n{EMOJI['podarok1']} Полученные бонусы\n<blockquote> {fmt_ref_bonus(ref_ucur)} скорости</blockquote></b>",
                                                   parse_mode="HTML", reply_markup=create_close_keyboard())
                        except:
                            pass

        data = await get_user_miner_data(user_id, now)
        if not data:
            return
        balance, base_speed, end_ts, x2_until, active_refs = data
        current_speed = base_speed + active_refs * 0.1
        if now < x2_until:
            current_speed *= 2
        remaining = max(0, end_ts - now)

        # Экран «активен» — только если реально есть время. started_mining сам по себе
        # не повод: раньше x2 ветка показывала «МАЙНИНГ АКТИВЕН» с 0 секунд.
        if remaining > 0:
            sponsor_line = ""
            if grant_seconds > 0:
                sponsors_count = grant_seconds // 900
                sponsor_line = f"{EMOJI['podarok1']} Засчитано {sponsors_count} спонсоров (+{grant_seconds // 60} минут)\n\n"
            text = (
                f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
                f"{sponsor_line}"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n"
                f"<blockquote>+ 15 минут к работе майнинга\n{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
            )
            keyboard = create_start_keyboard(is_active=True)
        else:
            # Восстановление после штрафа без начисления нового времени — показываем стартовое меню
            text = (
                f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
                f"{EMOJI['net']} Пригласите рефералов или подождите, когда появятся спонсоры, чтобы запустить майнер\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n"
                f"<blockquote>+ 15 минут к работе майнинга\n{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
            )
            keyboard = create_start_keyboard(is_active=False)
        # Тост по итогам проверки — что реально произошло. Раньше здесь всегда было
        # «Подписки восстановлены!», даже когда юзер просто подписался на новых спонсоров.
        if grant_seconds > 0:
            answer = f"+{grant_seconds // 60} мин начислено!"
            if had_penalty:
                answer = "Подписки восстановлены! " + answer
        elif started_mining:
            answer = "Запуск майнера!"
        elif had_penalty:
            answer = "Подписки восстановлены!"
        else:
            answer = "Готово"
        if not silent:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=active_message_id,
                                        parse_mode="HTML", reply_markup=keyboard)
        if callback:
            await callback.answer(answer, show_alert=False)
    except Exception:
        traceback.print_exc()
        if callback:
            try:
                await callback.answer("Произошла ошибка.", show_alert=True)
            except:
                pass


# Обработчик для кнопки "Закрыть"
@dp.callback_query(lambda call: call.data == "close")
async def handle_close(callback_query: types.CallbackQuery):
    """
    Удаляет сообщение, в котором находится кнопка "Закрыть"
    """
    try:
        await callback_query.message.delete()
    except Exception:
        # Если сообщение уже удалено или нет прав
        await callback_query.answer("Сообщение уже удалено", show_alert=False)


async def add_mining_bonus(user_id: int, seconds: int, now: int):
    async with connect_db() as db:
        cur = await db.execute(
            """
            SELECT is_active, mine_end_ts
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )

        row = await cur.fetchone()

        if not row:
            return

        is_active, mine_end_ts = row

        if is_active and (mine_end_ts or 0) > now:
            # Майнер реально работает — продлеваем его
            await db.execute(
                """
                UPDATE users
                SET mine_end_ts = mine_end_ts + ?
                WHERE user_id = ?
                """,
                (seconds, user_id)
            )
        else:
            # Майнер остановлен или его время истекло — кладем время в запас
            await db.execute(
                """
                UPDATE users
                SET bonus_mining_seconds = bonus_mining_seconds + ?
                WHERE user_id = ?
                """,
                (seconds, user_id)
            )

        await db.commit()


async def show_subscribe_prompt(bot: Bot, user_id: int, chat_id: int, message_id: int = None):
    """Показывает экран обязательной подписки — только каналы, на которые пользователь НЕ подписан."""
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
        row = [InlineKeyboardButton(text=ch["name"], url=ch["url"], icon_custom_emoji_id=emoji_id('sub_click')) for ch in unsubscribed[i:i + 2]]
        kb.row(*row)
    kb.row(InlineKeyboardButton(text="Проверить", callback_data="check_miner_sub", icon_custom_emoji_id=emoji_id('check_btn'), style="success"))
    
    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, parse_mode='HTML', reply_markup=kb.as_markup())
        except Exception:
            try:
                await bot.send_message(chat_id, text, reply_markup=kb.as_markup(), parse_mode='HTML')
            except:
                pass
        return False


@dp.callback_query(F.data == "start_miner")
async def start_miner(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    ucur = await user_currency(user_id)
    now = int(time.time())
    if now - _miner_start_ts.get(user_id, 0) < _MINER_START_COOLDOWN_SECONDS:
        await callback.answer("⏳ Секунду...", show_alert=True)
        return
    _miner_start_ts[user_id] = now
    async with connect_db() as db:
        cur = await db.execute("""
            SELECT referrer_id, speed, first_mine, bonus_mining_seconds,
                   sponsor_penalty_notified, unsubscribed_links,
                   is_active, mine_end_ts
            FROM users WHERE user_id = ?
        """, (user_id,))
        row = await cur.fetchone()
    if not row:
        await callback.answer("Ошибка.", show_alert=True)
        return
    referrer_id, base_speed, first_mine, bonus_seconds, penalty_notified, unsub_json, is_active, mine_end_ts = row

    # П.3: если майнер уже активен — не запускаем повторно
    if is_active == 1 and mine_end_ts and mine_end_ts > now:
        await callback.answer("⏳ Майнер уже активен", show_alert=True)
        return

    # 1. ОБЯЗАТЕЛЬНАЯ подписка на OWN-спонсоров
    subscribed = await show_subscribe_prompt(bot, user_id, callback.message.chat.id, callback.message.message_id)
    if not subscribed:
        await callback.answer()
        return
    
    # User already subscribed to own channels - record subscribed events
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

    # 2. Проверяем PiarFlow спонсоры (только если НЕ первый запуск)
    # Сначала проверяем penalty / unsubscribed PiarFlow
    if penalty_notified or parse_json_list(unsub_json):
        kb_pf, _, _, _ = await build_penalty_keyboard(bot, user_id, callback.message.chat.id)
        await callback.message.edit_text(
            f"<b>{EMOJI['krest']} Вы отписались от спонсоров\n\n"
            f"{EMOJI['cat']} Подпишитесь снова, чтобы запустить майнер!</b>",
            parse_mode="HTML",
            reply_markup=kb_pf)
        await callback.answer("Подпишитесь на спонсоров", show_alert=False)
        return

    # Бонусы рефереру начисляются ТОЛЬКО при РЕАЛЬНОМ старте майнера.
    # Здесь начислений нет: если спонсоров нет и майнер не запустился, бонус не выдаётся.
    # Сам механизм — ниже в блоке first_mine == 0 (первый реальный запуск).

    async with connect_db() as db:
        await db.execute("UPDATE users SET sponsor_action='start' WHERE user_id=?", (user_id,))
        await db.commit()

    if first_mine == 0:
        async with connect_db() as db:
            cur = await db.execute("UPDATE users SET first_mine=1 WHERE user_id=? AND first_mine=0", (user_id,))
            if cur.rowcount != 1:
                await callback.answer("⏳ Майнер уже активен", show_alert=True)
                return
            # Первый запуск - только базовые 15 минут, НЕ добавляем bonus_mining_seconds
            # оно должно добавляться через add_mining_bonus для избежания дублирования
            mining_time = 900
            await db.execute(
                "UPDATE users SET is_active=1, last_mine_ts=?, mine_end_ts=?, miner_activations=miner_activations+1, miner_without_sponsors=miner_without_sponsors+1 WHERE user_id=?",
                (now, now + mining_time, user_id))

            # Создаем запись в mining_history
            data = await get_user_miner_data(user_id, now)
            if data:
                balance, base_speed, end_ts, x2_until, active_refs = data
                current_speed = base_speed + active_refs * 0.1
                x2_active = 1 if now < x2_until else 0
                if x2_active:
                    current_speed *= 2
                await db.execute("""
                    INSERT INTO mining_history (
                        user_id,
                        start_ts,
                        end_ts,
                        base_speed,
                        active_refs,
                        x2_active,
                        mined_stars,
                        mining_seconds
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 0, 0)
                """, (
                    user_id,
                    now,
                    now + mining_time,
                    base_speed,
                    active_refs,
                    x2_active
                ))

            await db.commit()

        # Майнер реально запущен (первый запуск) — начисляем бонус +15 минут рефереру
        # (INSERT OR IGNORE — атомарно, защита от двойного начисления)
        if referrer_id and referrer_id != user_id:
            ref_bonus_given = False
            async with connect_db() as db:
                cur = await db.execute(
                    "INSERT OR IGNORE INTO referral_bonuses (referrer_id, referee_id, bonus_type, created_at) VALUES (?,?,'time',?)",
                    (referrer_id, user_id, now)
                )
                if cur.rowcount == 1:
                    cur2 = await db.execute("SELECT is_active, mine_end_ts FROM users WHERE user_id = ?",
                                            (referrer_id,))
                    prow = await cur2.fetchone()
                    if prow:
                        if prow[0] and prow[1] and prow[1] > now:
                            await db.execute("UPDATE users SET mine_end_ts = mine_end_ts + ?, ref_earned = ref_earned + 1, completed_count = completed_count + 1 WHERE user_id = ?",
                                             (900, referrer_id))
                        else:
                            await db.execute(
                                "UPDATE users SET bonus_mining_seconds = bonus_mining_seconds + ?, ref_earned = ref_earned + 1, completed_count = completed_count + 1 WHERE user_id = ?",
                                (900, referrer_id))
                    ref_bonus_given = True
                await db.commit()
            if ref_bonus_given:
                try:
                    ref_name = callback.from_user.first_name or callback.from_user.username or "пользователь"
                    ref_ucur = await user_currency(referrer_id)
                    await bot.send_message(referrer_id,
                                           f"<b>{EMOJI['miner']} Ваш реферал <code>{ref_name}</code> запустил майнер!\n\n{EMOJI['podarok1']} Полученные бонусы\n<blockquote> + 15 минут майнинга\n {fmt_ref_bonus(ref_ucur)} скорости</blockquote></b>",
                                           parse_mode="HTML", reply_markup=create_close_keyboard())
                except:
                    pass

        data = await get_user_miner_data(user_id, now)
        if not data: return
        balance, base_speed, end_ts, x2_until, active_refs = data
        current_speed = base_speed + active_refs * 0.1
        if now < x2_until: current_speed *= 2
        remaining = max(0, end_ts - now)
        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
            f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\n"
            f"<blockquote>+ 15 минут к работе майнинга\n{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=create_start_keyboard(is_active=True))
        await callback.answer("Майнинг запущен")
        return

    result = await sponsor_integration.get_sponsors_for_user(user_id, callback.message.chat.id)
    sponsors = [{"link": s.url, "title": s.title, "status": "subscribed"} for s in result]

    if sponsors:
        async with connect_db() as db:
            cur = await db.execute("SELECT sponsor_links, sponsors_completed_links FROM users WHERE user_id = ?",
                                   (user_id,))
            sl_row = await cur.fetchone()
        old_set = set(parse_json_list(sl_row[0]) if sl_row else [])
        completed_set = set(parse_json_list(sl_row[1]) if sl_row else [])
        unsub_set = set(parse_json_list(unsub_json))

        # Показываем и начисляем только НОВЫХ спонсоров (уже активные не дублируем).
        # Отписанных ранее тоже не показываем — чтобы не обещать время,
        # которое не засчитается (в check_sponsors_background они идут как "returned").
        # Выполненные не выдаём повторно.
        new_sponsors = [s for s in sponsors if
                        s.get("link") and s["link"] not in old_set and s["link"] not in unsub_set and s[
                            "link"] not in completed_set]

        if not new_sponsors:
            # Новых pf-спонсоров нет — показываем linkni-кнопки (всегда в конце списка)
            if await own_channels_completed(user_id):
                own_unsub_n = 0
            else:
                _, own_unsub_n = await check_own_channels_subscription(bot, user_id)
            own_promise = len(CHANNELS) if own_unsub_n > 0 else 0
            total_minutes = (own_promise + sponsor_linkni.SLOTS) * 15
            await callback.message.edit_text(
                f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!\n\n"
                f"{EMOJI['time']} +15 минут за спонсора "
                f"(<code>{own_promise + sponsor_linkni.SLOTS} × 15 = {total_minutes}</code> минут)\n\n"
                f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
                parse_mode="HTML",
                reply_markup=await combined_sponsors_kb(bot, user_id, [])
            )
            return

        links = [s["link"] for s in new_sponsors]
        total_minutes = len(links) * 15
        async with connect_db() as db:
            await db.execute(
                "UPDATE users SET miner_with_sponsors=miner_with_sponsors+1, pending_sponsor_links=?, piarflow_links=?, no_sponsors_flag=0 WHERE user_id=?",
                (json.dumps(links), json.dumps(links), user_id)
            )
            await db.commit()

        if await own_channels_completed(user_id):
            own_unsub_n = 0
        else:
            _, own_unsub_n = await check_own_channels_subscription(bot, user_id)
        own_promise = len(CHANNELS) if own_unsub_n > 0 else 0
        total_minutes = (len(new_sponsors) + own_promise + sponsor_linkni.SLOTS) * 15
        await callback.message.edit_text(
            f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!\n\n"
            f"{EMOJI['time']} +15 минут за спонсора "
            f"(<code>{len(new_sponsors) + own_promise + sponsor_linkni.SLOTS} × 15 = {total_minutes}</code> минут)\n\n"
            f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
            parse_mode="HTML",
            reply_markup=await combined_sponsors_kb(bot, user_id, new_sponsors)
        )
        return

    data = await get_user_miner_data(user_id, now)
    if not data:
        return

    balance, base_speed, end_ts, x2_until, active_refs = data

    current_speed = base_speed + active_refs * 0.1
    if now < x2_until:
        current_speed *= 2

    remaining = max(0, end_ts - now)

    # Спонсоров пиарфлоу нет — предлагаем свои каналы (промо-время в запасе не тратится)
    if await own_channels_completed(user_id):
        my_ok_own, own_unsub_n = True, 0
    else:
        my_ok_own, own_unsub_n = await check_own_channels_subscription(bot, user_id)
    if not my_ok_own:
        await callback.message.edit_text(
            f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!\n\n"
            f"{EMOJI['time']} +15 минут за спонсора "
            f"(<code>{len(CHANNELS)} × 15 = {len(CHANNELS) * 15}</code> минут)\n\n"
            f"{EMOJI['voskl']} Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</b>",
            parse_mode="HTML",
            reply_markup=await sub_check_kb(bot, user_id)
        )
        await callback.answer()
        return

    if bonus_seconds > 0:
        async with connect_db() as db:
            cur = await db.execute("""
                UPDATE users SET is_active = 1, last_mine_ts = ?, mine_end_ts = ?,
                    miner_activations = miner_activations + 1,
                    miner_without_sponsors = miner_without_sponsors + 1,
                    bonus_mining_seconds = 0, no_sponsors_flag = 0
                WHERE user_id = ? AND is_active = 0
            """, (now, now + bonus_seconds, user_id))
            started_ext = cur.rowcount == 1
            await db.commit()
        if not started_ext:
            await callback.answer("⏳ Майнер уже активен", show_alert=True)
            return
        data = await get_user_miner_data(user_id, now)
        if data:
            balance, base_speed, end_ts, x2_until, active_refs = data
            current_speed = base_speed + active_refs * 0.1
            if now < x2_until:
                current_speed *= 2
            remaining = max(0, end_ts - now)
        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
            f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\n"
            f"<blockquote>+ 15 минут к работе майнинга\n{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=create_start_keyboard(is_active=True))
        await callback.answer("Майнинг запущен")
        return

    # pf-спонсоров нет и бонусов нет — linkni-кнопки (награда через «Проверить»)
    await callback.message.edit_text(
        f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!\n\n"
        f"{EMOJI['time']} +15 минут за спонсора "
        f"(<code>{sponsor_linkni.SLOTS} × 15 = {sponsor_linkni.SLOTS * 15}</code> минут)\n\n"
        f"{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
        parse_mode="HTML",
        reply_markup=await combined_sponsors_kb(bot, user_id, [])
    )
    return


@dp.callback_query(F.data == "speed")
async def speed(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    now = int(time.time())

    # 1. Получаем базовые данные и новые счетчики статистики
    async with connect_db() as db:
        cur = await db.execute(
            """
            SELECT 
                is_active,
                speed_x2_until,
                time_sponsors,
                -- Новые поля для Х2 через спонсоров
                x2_with_sponsors,
                x2_without_sponsors,
                unsubscribed_links,
                sponsor_penalty_notified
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
        x2_without_sponsors,
        unsub_json,
        penalty_notified
    ) = row

    # Пока штраф активен — Х2 не выдаётся: показываем всех спонсоров,
    # от которых отписался (свои каналы + PiarFlow) + новых (если будут).
    if penalty_notified or parse_json_list(unsub_json):
        kb, _, _, _ = await build_penalty_keyboard(bot, user_id, callback.message.chat.id)
        await callback.message.edit_text(
            PENALTY_STOP_TEXT.format(krest=EMOJI['krest'], miner=EMOJI['miner'], speed=EMOJI['speed'],
                                     cat=EMOJI['cat']),
            parse_mode="HTML",
            reply_markup=kb)
        await callback.answer("Подпишитесь на спонсоров", show_alert=False)
        return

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

    # Получаем спонсоров через SponsorIntegration
    result = await sponsor_integration.get_sponsors_for_user(user_id, callback.message.chat.id)
    sponsors = [{"link": s.url, "title": s.title, "status": "subscribed"} for s in result]

    if sponsors:
        async with connect_db() as db:
            cur = await db.execute("SELECT sponsor_links, sponsors_completed_links FROM users WHERE user_id = ?",
                                   (user_id,))
            sl_row = await cur.fetchone()
        old_set = set(parse_json_list(sl_row[0]) if sl_row else [])
        completed_set = set(parse_json_list(sl_row[1]) if sl_row else [])
        unsub_set = set(parse_json_list(unsub_json))

        # Показываем и начисляем только НОВЫХ спонсоров (уже активные не дублируем).
        # Отписанных ранее тоже не показываем — чтобы не обещать Х2,
        # которое не засчитается (в check_sponsors_background они идут как "returned").
        # Выполненные не выдаём повторно.
        new_sponsors = [s for s in sponsors if
                        s.get("link") and s["link"] not in old_set and s["link"] not in unsub_set and s[
                            "link"] not in completed_set]

        if not new_sponsors:
            sponsors = []
        else:
            links = [s["link"] for s in new_sponsors]

            async with connect_db() as db:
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

            sponsors = new_sponsors
            print("SAVED SPONSOR LINKS:", links)
            print("SPONSOR ACTION SET: x2")

    else:
        print("PIARFLOW RETURNED EMPTY SPONSORS - OLD LINKS KEEP")
        async with connect_db() as db:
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
                f"<b>{EMOJI['cat']} Подпишитесь на спонсоров, чтобы получить Х2 скорость!\n\n{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
                parse_mode="HTML",
                reply_markup=await sub_check_kb(bot, user_id)
            )

            async with connect_db() as db:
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

        async with connect_db() as db:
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

    # Показываем клавиатуру со спонсорами (+ свои каналы)
    await callback.message.edit_text(
        f"{EMOJI['cat']} <b>Подпишитесь на спонсоров для получения Х2 скорости!\n\n{EMOJI['voskl']} <code>Не отписывайтесь от спонсоров в течение 24ч, чтобы не получить штраф!</code></b>",
        parse_mode="HTML",
        reply_markup=await combined_sponsors_kb(bot, user_id, sponsors)
    )

    async with connect_db() as db:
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

    async with connect_db() as db:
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
    ucur = await user_currency(user_id)
    now = int(time.time())

    async with connect_db() as db:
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

        # Проверяем реальное наличие времени
        actually_active = is_active == 1 and now < mine_end_ts

        if actually_active:
            remaining = max(0, mine_end_ts - now)
            duration_str = format_duration(int(remaining))
            text = (
                f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(user_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n<blockquote>+ 15 минут к работе майнинга\n{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
            )
        else:
            text = (
                f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(user_speed, ucur)}\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
                f"<blockquote><i>Нажмите {EMOJI['napravo']} «Запустить майнер» чтобы начать майнить</i></blockquote></b>"
            )

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=create_start_keyboard(is_active=actually_active)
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
                text="Топ игроков",
                callback_data="top",
                icon_custom_emoji_id="5280769763398671636"
            ),
            InlineKeyboardButton(
                text="Помощь",
                callback_data="help",
                icon_custom_emoji_id="5409181322679706928"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="Вывести",
                callback_data="withdraw", icon_custom_emoji_id="5303257091174068625"
            )
        ])

    else:
        buttons.append([
            InlineKeyboardButton(text="Запустить майнер", callback_data="start_miner", style='success',
                                 icon_custom_emoji_id="5325872507759124625")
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
                text="Топ игроков",
                callback_data="top",
                icon_custom_emoji_id="5280769763398671636"
            ),
            InlineKeyboardButton(
                text="Помощь",
                callback_data="help",
                icon_custom_emoji_id="5409181322679706928"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="Вывести",
                callback_data="withdraw", icon_custom_emoji_id="5303257091174068625"
            )
        ])


    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def mining_loop():
    while True:
        try:
            now = int(time.time())

            async with connect_db() as db:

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
                                speeds_map[user_id],
                                speed_x2_until
                            )
                        )

                        continue

                    current_speed = speeds_map[user_id]

                    if speed_x2_until and now < speed_x2_until:
                        current_speed *= 2

                    gain = (
                                   current_speed / 3600
                           ) * delta

                    # Обновляем запись в mining_stats
                    # Полночь по МСК (П.19): все дневные бакеты считаются в московском времени
                    msk_midnight = datetime.now(MOSCOW_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
                    day_start = int(msk_midnight.timestamp())

                    stats_cur = await db.execute("""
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

                    if stats_cur.rowcount == 0:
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

                    # Обновляем запись в mining_history
                    x2_active = 1 if (speed_x2_until and now < speed_x2_until) else 0

                    history_cur = await db.execute("""
                        UPDATE mining_history
                        SET
                            mined_stars = mined_stars + ?,
                            mining_seconds = mining_seconds + ?
                        WHERE user_id = ? AND start_ts = ?
                    """, (
                        gain,
                        delta,
                        user_id,
                        last_ts
                    ))

                    print(
                        f"user={user_id} "
                        f"history_rowcount={history_cur.rowcount} "
                        f"gain={gain:.6f} "
                        f"delta={delta}"
                    )

                    # Если запись не найдена (после перезапуска бота), создаем новую
                    if history_cur.rowcount == 0:
                        cur_refs = await db.execute(
                            "SELECT COUNT(*) FROM users WHERE referrer_id = ? AND is_active = 1",
                            (user_id,)
                        )
                        active_refs = (await cur_refs.fetchone())[0]
                        await db.execute("""
                            INSERT INTO mining_history (user_id, start_ts, end_ts, base_speed, active_refs, x2_active, mined_stars, mining_seconds)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """, (user_id, last_ts, end_ts, base_speed, active_refs, x2_active, gain, delta))

                    await db.execute("""
                        UPDATE users
                        SET
                            balance = balance + ?,
                            total_mining_seconds = total_mining_seconds + ?
                        WHERE user_id = ?
                    """, (
                        gain,
                        delta,
                        user_id
                    ))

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
                    speed,
                    speed_x2_until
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

                async with connect_db() as db:
                    cur = await db.execute("""
                        SELECT COUNT(*)
                        FROM users
                        WHERE referrer_id = ?
                          AND is_active = 1
                          AND user_id != ?
                    """, (user_id, user_id))
                    user_active_refs = (await cur.fetchone())[0]

                # speed уже включает бонус за активных рефералов (speeds_map)
                display_speed = speed
                ucur = await user_currency(user_id)

                if speed_x2_until and now < speed_x2_until:
                    display_speed *= 2

                text = (
                    f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                    f"┌ {EMOJI['balans']} Баланс — "
                    f"{fmt_money(balance, ucur)}\n"
                    f"├ {EMOJI['speed']} Скорость — "
                    f"{fmt_speed_str(display_speed, ucur)}\n"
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


        except Exception:
            print(traceback.format_exc())

        await asyncio.sleep(1)


@dp.callback_query(F.data == "wallet")
async def wallet_callback(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    ucur = await user_currency(user_id)
    balance = await get_user_balance(user_id)
    await callback.message.edit_text(
        f"<b>{EMOJI['balance']} Баланс: {fmt_money(balance, ucur)}</b>",
        parse_mode="HTML",
        reply_markup=create_wallet_keyboard()
    )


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
        await _check_sub_inner(callback, user_id)
    finally:
        _release_check(user_id)


async def _check_sub_inner(callback: CallbackQuery, user_id: int):
    async with connect_db() as db:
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
        title="Пополнение Stars",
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


def format_wait(td: timedelta) -> str:
    total_seconds = max(0, int(td.total_seconds()))
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes} мин {seconds} сек"


def parse_utc(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def update_gifts_cost(user_id: int, cost: int):
    async with connect_db() as db:
        await db.execute('UPDATE users SET total_gifts_cost = total_gifts_cost + ? WHERE user_id = ?', (cost, user_id))
        await db.commit()


STREAK_REWARDS = {
    1: 600,  # 10 минут
    2: 1500,  # 25 минут
    3: 2400,  # 40 минут
    4: 3300,  # 55 минут
    5: 4200,  # 70 минут
    6: 5100,  # 85 минут
}

STREAK_REWARDS_TEXT = (
    f"{EMOJI['podarok']} Награды за серию:\n"
    f"{EMOJI['fire1']} День 1: +10 минут\n"
    f"{EMOJI['fire2']} День 2: +25 минут\n"
    f"{EMOJI['fire3']} День 3: +40 минут\n"
    f"{EMOJI['fire4']} День 4: +55 минут\n"
    f"{EMOJI['fire5']} День 5: +70 минут\n"
    f"{EMOJI['fire6']} День 6: +85 минут\n"
    f"{EMOJI['fire7']} День 7+: +100 минут"
)


def moscow_date() -> str:
    return datetime.now(ZoneInfo("Europe/Moscow")).strftime("%Y-%m-%d")


def get_streak_reward(streak: int) -> int:
    if streak >= 7:
        return 6000  # 100 минут
    return STREAK_REWARDS.get(streak, 600)


def get_streak_reward_minutes(streak: int) -> int:
    return get_streak_reward(streak) // 60


async def update_activity_streak(db, user_id: int) -> tuple[int, str]:
    """Обновляет серию: сброс если день пропущен без выполнения. Возвращает (streak, today_date)."""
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
    # Новый день — проверяем непрерывность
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


async def has_bio_bonus(bot, user_id: int) -> bool:
    try:
        chat = await bot.get_chat(user_id)
        return BONUS_TEXT.lower() in (chat.bio or "").lower()
    except Exception:
        return False


STREAK_EMOJIS = {
    1: EMOJI["fire1"],
    2: EMOJI["fire2"],
    3: EMOJI["fire3"],
    4: EMOJI["fire4"],
    5: EMOJI["fire5"],
    6: EMOJI["fire6"],
    7: EMOJI["fire7"],
}


@dp.callback_query(F.data == "bonus")
async def activity_bonus_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    bio_ok = await has_bio_bonus(bot, user_id)

    # Если есть активный штраф — показываем только штрафных спонсоров
    if await has_active_penalty(user_id):
        kb = await build_penalty_only_keyboard(bot, user_id, callback.message.chat.id)
        await callback.message.edit_text(
            f"<b>{EMOJI['krest']} У вас есть активный штраф за отписку от спонсоров "
            f"менее чем через 24 часа\n\n"
            f"{EMOJI['invited']} Подпишитесь снова, чтобы иметь возможность "
            f"получать бонус</b>",
            parse_mode="HTML",
            reply_markup=kb
        )
        await callback.answer()
        return

    async with connect_db() as db:
        streak, today = await update_activity_streak(db, user_id)
        progress = await check_activity_bonus(db, user_id, bio_ok)
    streak_emoji = STREAK_EMOJIS.get(min(streak, 7), EMOJI["fire7"])
    bar = create_progress_bar(int(progress["total_pct"]), 0, 100, 100, 10)

    mining_status = (
        f"{EMOJI['da'] if progress['mining'] >= 120 else EMOJI['krest']} "
        f"{progress['mining']}/120 мин ({progress['mining_pct']:.0f}%)"
    )

    refs_status = (
        f"{EMOJI['da'] if progress['refs'] >= 3 else EMOJI['krest']} "
        f"{progress['refs']}/3 реф-ов ({progress['refs_pct']:.0f}%)"
    )

    bio_status = (
        f"{EMOJI['da'] if bio_ok else EMOJI['krest']} "
        f"{'Выполнено' if bio_ok else 'Не выполнено'} ({progress['bio_pct']:.0f}%)"
    )

    reward_min = get_streak_reward_minutes(streak)

    if progress["all_done"] and not progress["claimed"]:
        status_line = f"{EMOJI['da']} Все условия выполнены!"
        reward_line = f"{EMOJI['podarok1']} Боунс: +{reward_min} минут майнинга ({streak_emoji} день {streak})"
    elif progress["claimed"]:
        status_line = f"{EMOJI['da']} Бонус получен!"
        reward_line = f"{EMOJI['podarok1']} Получено +{reward_min} минут ({streak_emoji} день {streak})"
    else:
        status_line = f"{EMOJI['info']} Прогресс — {progress['total_pct']:.0f}%"
        reward_line = f"{EMOJI['podarok1']} Бонус: +{reward_min} минут майнинга ({streak_emoji} день {streak})"

    await callback.message.edit_text(
        f"<b>{EMOJI['bonus']} Бонус за активность\n\n"
        f"<blockquote>Серия выполнения — {streak_emoji} день {streak}\n"
        f"{bar} {EMOJI['podarok1']}\n"
        f"{status_line}</blockquote>\n\n"
        f"{EMOJI['miner']} Майнить 120 минут\n{mining_status}\n\n"
        f"{EMOJI['referals']} Пригласить 3 реферала\n{refs_status}\n\n"
        f"{EMOJI['eye']} Иметь приписку в био\n{bio_status}\n\n"
        f"<blockquote expandable>{STREAK_REWARDS_TEXT}</blockquote>\n\n"
        f"<blockquote>{reward_line}\n"
        f"{EMOJI['info']} Приписка: <code>{BONUS_TEXT}</code></blockquote></b>",
        parse_mode="HTML",
        reply_markup=bonus_keyboard(claimed=progress["claimed"])
    )

    await callback.answer()


async def check_activity_bonus(db, user_id: int, bio_ok: bool = False) -> dict:
    """Проверяет 3 условия бонуса за активность."""
    today = datetime.now(ZoneInfo("Europe/Moscow"))
    day_start = int(today.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    now = int(time.time())

    # Считаем майнинг за сегодня из mining_history
    cur = await db.execute("""
        SELECT COALESCE(SUM(mining_seconds), 0)
        FROM mining_history
        WHERE user_id = ? AND start_ts >= ?
    """, (user_id, day_start))
    mining_today = (await cur.fetchone())[0] or 0

    # Добавляем текущий активный майнинг (если он начался сегодня)
    cur = await db.execute("""
        SELECT is_active, last_mine_ts, mine_end_ts
        FROM users
        WHERE user_id = ?
    """, (user_id,))
    row = await cur.fetchone()
    if row:
        is_active, last_mine_ts, mine_end_ts = row
        if is_active and last_mine_ts >= day_start:
            # Майнинг активен и начался сегодня - добавляем текущее время
            active_mining = min(now, mine_end_ts) - last_mine_ts
            mining_today += active_mining

    # Считаем рефералов за сегодня (с 00:00 МСК), только те, кто запустил майнер хотя бы 1 раз.
    # registration_date хранится в UTC — сравниваем с началом суток по МСК
    cur = await db.execute("""
        SELECT COUNT(*) FROM users
        WHERE referrer_id = ? AND datetime(registration_date) >= datetime(?, 'unixepoch') AND miner_activations >= 1
    """, (user_id, day_start))
    refs_today = (await cur.fetchone())[0] or 0

    cur = await db.execute("""
        SELECT activity_bonus_claimed
        FROM users
        WHERE user_id = ?
    """, (user_id,))
    row = await cur.fetchone()

    if not row:
        return {
            "mining": 0,
            "refs": 0,
            "bio": False,
            "claimed": False,
            "mining_pct": 0,
            "refs_pct": 0,
            "bio_pct": 0,
            "total_pct": 0,
            "all_done": False,
        }

    claimed = row[0]
    mining_min = min(int(mining_today or 0) // 60, 120)
    refs_count = min(refs_today or 0, 3)

    mining_pct = (mining_min / 120) * 100
    refs_pct = (refs_count / 3) * 100
    bio_pct = 100.0 if bio_ok else 0.0

    total_pct = (
            mining_pct * 0.4 +
            refs_pct * 0.4 +
            bio_pct * 0.2
    )

    return {
        "mining": mining_min,
        "refs": refs_count,
        "bio": bio_ok,
        "claimed": bool(claimed),
        "mining_pct": mining_pct,
        "refs_pct": refs_pct,
        "bio_pct": bio_pct,
        "total_pct": total_pct,
        "all_done": total_pct >= 100,
    }


def bonus_keyboard(claimed=False):
    buttons = []
    if not claimed:
        buttons.append([InlineKeyboardButton(
            text="Получить бонус",
            callback_data="claim_activity_bonus", icon_custom_emoji_id="5274008024585871702", style="success"
        )])
    buttons.append([InlineKeyboardButton(
        text="Назад",
        callback_data="back_to_promo", icon_custom_emoji_id="5258236805890710909"
    )])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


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


async def _ensure_activity_bonus_schema_miner(db):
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
        "activity_streak": "INTEGER DEFAULT 0",
        "activity_streak_date": "TEXT DEFAULT ''",
    }.items():
        if col_name not in cols:
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")
            except Exception:
                pass


@dp.callback_query(F.data == "claim_activity_bonus")
async def claim_activity_bonus(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    now = int(time.time())
    bio_ok = await has_bio_bonus(bot, user_id)
    async with connect_db() as db:
        streak, today = await update_activity_streak(db, user_id)
        progress = await check_activity_bonus(db, user_id, bio_ok)
    streak_emoji = STREAK_EMOJIS.get(min(streak, 7), EMOJI["fire7"])
    if not progress["all_done"]:
        await callback.answer("Выполните все условия!", show_alert=True)
        return
    if progress["claimed"]:
        await callback.answer("Бонус уже получен!", show_alert=True)
        return
    reward = get_streak_reward(streak)
    reward_min = reward // 60
    try:
        async with connect_db() as db:
            await _ensure_activity_bonus_schema_miner(db)
            await db.execute(
                "UPDATE users SET activity_bonus_claimed=1, activity_bonus_max_claimed = MAX(COALESCE(activity_bonus_max_claimed,0), ?) WHERE user_id=?",
                (streak, user_id)
            )
            # Получил бонус — ставим под контроль приписку в био
            await db.execute(
                "INSERT OR REPLACE INTO bio_penalty (user_id, status, warning_ts, deadline, message_id) VALUES (?, 'none', 0, 0, 0)",
                (user_id,)
            )
            await db.commit()
        await add_mining_bonus(user_id, reward, now)
    except Exception as e:
        print("CLAIM ACTIVITY BONUS ERROR:", e)
        traceback.print_exc()
        await callback.answer("Ошибка начисления бонуса. Попробуйте позже", show_alert=True)
        return
    await callback.answer(f"+{reward_min} минут майнинга!", show_alert=True)
    async with connect_db() as db:
        progress = await check_activity_bonus(db, user_id, True)
    bar = create_progress_bar(int(progress["total_pct"]), 0, 100, 100, 10)
    await callback.message.edit_text(
        f"<b>{EMOJI['bonus']} Бонус за активность\n\n"
        f"<blockquote>Серия выполнения — {streak_emoji} день {streak}\n"
        f"{bar}\n"
        f"{EMOJI['da']} Бонус получен!</blockquote>\n\n"
        f"{EMOJI['miner']} Майнить 120 минут\n{EMOJI['da']} 120/120 мин (100%)\n\n"
        f"{EMOJI['referals']} Пригласить 3 реферала\n{EMOJI['da']} {progress['refs']}/3 реф-ов (100%)\n\n"
        f"{EMOJI['eye']} Иметь приписку в био\n{EMOJI['da']} Активен (100%)\n\n"
        f"<blockquote expandable>{STREAK_REWARDS_TEXT}</blockquote>\n\n"
        f"<blockquote>{EMOJI['podarok1']} +{reward_min} минут майнинга начислено! ({streak_emoji} день {streak})</blockquote>\n\n{EMOJI['time']} <code>Возвращайтесь завтра!</code></b>",
        parse_mode="HTML",
        reply_markup=bonus_keyboard(claimed=True)
    )


@dp.callback_query(F.data == "back_to_promo")
async def back_to_promo(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback.from_user.id
    ucur = await user_currency(user_id)
    now = int(time.time())
    async with connect_db() as db:
        cur = await db.execute("SELECT is_active, no_sponsors_flag FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
    is_active, no_sponsors = row if row else (0, 0)
    if is_active:
        await show_miner_menu(user_id, callback.message)
    elif no_sponsors:
        data = await get_user_miner_data(user_id, now)
        if data:
            balance, base_speed, end_ts, x2_until, active_refs = data
            current_speed = base_speed + active_refs * 0.1
            if now < x2_until: current_speed *= 2
            remaining = max(0, end_ts - now)
            await callback.message.edit_text(
                f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n"
                f"<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code>"
                f"</blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n"
                f"<blockquote>+ 15 минут к работе майнинга\n"
                f"{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Продлить майнер", callback_data="start_miner",
                                          icon_custom_emoji_id="5344026935087346880", style="success")],
                    [InlineKeyboardButton(text="Бонус", callback_data="bonus",
                                          icon_custom_emoji_id="5278467510604160626"),
                     InlineKeyboardButton(text="Промокод", callback_data="promo",
                                          icon_custom_emoji_id="5204136981218495781")],
                    [InlineKeyboardButton(text="Топ игроков", callback_data="top",
                                          icon_custom_emoji_id="5280769763398671636"),
                     InlineKeyboardButton(text="Помощь", callback_data="help",
                                          icon_custom_emoji_id="5409181322679706928")],
                    [InlineKeyboardButton(text="Вывести", callback_data="withdraw",
                                          icon_custom_emoji_id="5303257091174068625")]
                ])
            )
    else:
        await show_miner_menu(user_id, callback.message)
    await callback.answer()


@dp.callback_query(F.data == "promo")
async def promo(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id

    # Если есть активный штраф — показываем только штрафных спонсоров
    if await has_active_penalty(user_id):
        kb = await build_penalty_only_keyboard(bot, user_id, callback.message.chat.id)
        await state.clear()
        await callback.message.edit_text(
            f"<b>{EMOJI['krest']} У вас есть активный штраф за отписку от спонсоров "
            f"менее чем через 24 часа\n\n"
            f"{EMOJI['invited']} Подпишитесь снова, чтобы иметь возможность "
            f"активировать промокод</b>",
            parse_mode="HTML",
            reply_markup=kb
        )
        await callback.answer()
        return

    async with connect_db() as db:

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

    # подготовка ссылки на канал (канал в CHANNEL может быть 'mychannel', '@mychannel' или 'https://t.me/mychannel')
    if CHANNEL:
        ch = CHANNEL.lstrip("@")
        channel_url = CHANNEL if CHANNEL.startswith("http") else f"https://t.me/{ch}"
        tggifts_link = f'<a href="{channel_url}">ТЫК</a>'
    else:
        tggifts_link = "ТЫК"

    await callback.message.edit_text(
        f"<b>{EMOJI['podarok1']} Промокод\n\n{EMOJI['promo_reward']} Введите специальный код, чтобы получить звёзды, USDT или дополнительное время майнинга!\n\n"
        f"<blockquote>{EMOJI['raketa']} Промокоды выходят в нашем канале — {tggifts_link}</blockquote></b>",
        parse_mode="HTML",
        reply_markup=promo_back_keyboard()
    )

    await state.set_state(PromoState.waiting_code)

    await callback.answer()


class PromoState(StatesGroup):
    waiting_code = State()


@dp.message(Command("promo"))
async def create_promo(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    args = message.text.split()

    if len(args) not in (4, 5):
        await message.answer(
            "Использование:\n"
            "/promo stars 25 100\n"
            "/promo mining 3600 50\n"
            "/promo stars 25 100 mining:18000 (условие — майнить минимум 5:00:00)"
        )
        return

    _, type, amount, activations = args[:4]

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

    condition_type = None
    condition_value = 0
    if len(args) == 5:
        cond = args[4].strip().lower()
        if ":" in cond:
            cond_type, cond_val = cond.split(":", 1)
            if cond_type == "mining":
                try:
                    condition_value = int(cond_val)
                    condition_type = "mining"
                except:
                    await message.answer("Условие mining должно быть числом секунд, например mining:18000")
                    return
            else:
                await message.answer("Условие должно быть вида mining:<секунды>, например mining:18000")
                return
        else:
            await message.answer("Условие должно быть вида mining:<секунды>, например mining:18000")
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
            VALUES
            (
                ?, ?, ?, ?, ?, ?
            )
            """,
            (
                code,
                type,
                amount,
                activations,
                condition_type,
                condition_value
            )
        )

        await db.commit()

    if type == "stars":
        text = f"{amount}</code> {EMOJI['stars']}"
    else:
        text = f"{format_duration(amount)}</code> {EMOJI['miner']}"

    if condition_type == "mining":
        condition_text = f"\n{EMOJI['eye']} Условие: майнить минимум <code>{format_duration(condition_value)}</code>"
    else:
        condition_text = f"\n{EMOJI['eye']} Условие: без условий"

    await message.answer(
        f"<b>"
        f"{EMOJI['da']} Промокод <code>{code}</code> создан!\n\n"
        f"{EMOJI['eye']} Тип: <code>{type}</code>\n"
        f"{EMOJI['podarok1']} Награда: <code>{text}\n"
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


@dp.message(PromoState.waiting_code)
async def process_promo(message: Message, state: FSMContext):
    user_id = message.from_user.id
    code = message.text.strip().upper()
    now = int(time.time())

    try:
        await message.delete()
    except:
        pass

    async with connect_db() as db:

        cur = await db.execute(
            """
            SELECT active_message_id, currency
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )

        row = await cur.fetchone()

        active_message_id = row[0] if row else None
        ucur = row[1] if row and row[1] in ("stars", "usdt") else "stars"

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

            await edit_promo_message(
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
                activations,
                condition_type,
                condition_value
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

            await edit_promo_message(
                user_id,
                active_message_id,
                text
            )

            return

        promo_type, amount, activations, condition_type, condition_value = promo

        if activations <= 0:
            text = (
                f"<b>{EMOJI['sad']} Промокод закончился</b>"
            )

            await state.clear()

            await edit_promo_message(
                user_id,
                active_message_id,
                text
            )

            return

        # Проверяем условие активации
        if condition_type == "mining" and condition_value > 0:

            cur = await db.execute(
                """
                SELECT COALESCE(total_mining_seconds, 0)
                FROM users
                WHERE user_id = ?
                """,
                (user_id,)
            )

            row = await cur.fetchone()

            user_mined = row[0] if row else 0

            if user_mined < condition_value:
                text = (
                    f"<b>{EMOJI['krest']} Условие не выполнено\n\n"
                    f"{EMOJI['time']} Для активации этого промокода майнеру нужно проработать ещё "
                    f"<code>{format_duration(condition_value - user_mined)}</code> времени</b>"
                )

                await state.clear()

                await edit_promo_message(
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

            if ucur == "usdt":
                usd_num = f"{amount * USD_PER_STAR:.4f}".rstrip("0").rstrip(".")
                reward_text = f"{usd_num}</code> {USDT_EMOJI}"
            else:
                reward_text = f"{amount}</code> {EMOJI['stars']}"


        elif promo_type == "mining":

            cur = await db.execute(
                """
                SELECT is_active, mine_end_ts
                FROM users
                WHERE user_id = ?
                """,
                (
                    user_id,
                )
            )

            row = await cur.fetchone()

            is_active = row[0] if row else 0
            mine_end_ts = row[1] if row else 0

            if is_active and mine_end_ts and mine_end_ts > now:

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
                code,
                used_at
            )
            VALUES (?, ?, CURRENT_TIMESTAMP)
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
        f"{EMOJI['promo_reward']} Получено: "
        f"<code>{reward_text}"
        "</b>"
    )

    await edit_promo_message(
        user_id,
        active_message_id,
        text
    )


async def edit_promo_message(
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


async def show_miner_menu(
        user_id: int,
        message: types.Message
):
    ucur = await user_currency(user_id)
    now = int(time.time())

    async with connect_db() as db:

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

        # Проверяем реальное наличие времени
        has_time = mine_end_ts > now

        if has_time:
            duration_str = format_duration(mine_end_ts - now)
            text = (
                f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(display_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n"
                f"<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code>"
                f"</blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n"
                f"<blockquote>+ 15 минут к работе майнинга\n{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
            )
            keyboard = create_start_keyboard(True)
        else:
            duration_str = format_duration(mine_end_ts - now)
            text = (
                f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(display_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n"
                f"<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code>"
                f"</blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n"
                f"<blockquote>+ 15 минут к работе майнинга\n"
                f"{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
            )

            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Продлить майнер",
                            callback_data="start_miner",
                            icon_custom_emoji_id="5344026935087346880",
                            style="success"
                        )
                    ],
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
                    [
                        InlineKeyboardButton(
                            text="Топ игроков",
                            callback_data="top",
                            icon_custom_emoji_id="5280769763398671636"
                        ),
                        InlineKeyboardButton(
                            text="Помощь",
                            callback_data="help",
                            icon_custom_emoji_id="5409181322679706928"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Вывести",
                            callback_data="withdraw",
                            icon_custom_emoji_id="5303257091174068625"
                        )
                    ]
                ]
            )

    await message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=keyboard
    )


@dp.callback_query(F.data == "promo_back")
async def promo_back(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback.from_user.id
    ucur = await user_currency(user_id)
    now = int(time.time())
    async with connect_db() as db:
        cur = await db.execute("SELECT is_active, no_sponsors_flag, mine_end_ts FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
    is_active, no_sponsors, mine_end_ts = row if row else (0, 0, 0)

    # Проверяем реальное наличие времени
    actually_active = is_active == 1 and now < mine_end_ts

    if actually_active:
        await show_miner_menu(user_id, callback.message)
    elif no_sponsors:
        data = await get_user_miner_data(user_id, now)
        if data:
            balance, base_speed, end_ts, x2_until, active_refs = data
            current_speed = base_speed + active_refs * 0.1
            if now < x2_until: current_speed *= 2
            remaining = max(0, end_ts - now)
            await callback.message.edit_text(
                f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n"
                f"<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code>"
                f"</blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n"
                f"<blockquote>+ 15 минут к работе майнинга\n"
                f"{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Продлить майнер", callback_data="start_miner",
                                          icon_custom_emoji_id="5344026935087346880", style="success")],
                    [InlineKeyboardButton(text="Бонус", callback_data="bonus",
                                          icon_custom_emoji_id="5278467510604160626"),
                     InlineKeyboardButton(text="Промокод", callback_data="promo",
                                          icon_custom_emoji_id="5204136981218495781")],
                    [InlineKeyboardButton(text="Топ игроков", callback_data="top",
                                          icon_custom_emoji_id="5280769763398671636"),
                     InlineKeyboardButton(text="Помощь", callback_data="help",
                                          icon_custom_emoji_id="5409181322679706928")],
                    [InlineKeyboardButton(text="Вывести", callback_data="withdraw",
                                          icon_custom_emoji_id="5303257091174068625")]
                ])
            )
    else:
        await show_miner_menu(user_id, callback.message)
    await callback.answer()


# Состояния для FSM
class PaymentStates(StatesGroup):
    waiting_for_amount = State()
    stars_for_amount = State()
    waiting_withdraw_confirm = State()
    crypto_for_amount = State()
    crypto_waiting_confirm = State()
    admin_waiting_link = State()


MIN_WITHDRAW_USD = 0.75
MAX_WITHDRAW_USD = 150.0
crypto_withdrawals = {}


@dp.callback_query(lambda c: c.data == 'deposit')
async def deposit_callback(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    ucur = await user_currency(user_id)
    balance = await get_user_balance(user_id)

    await callback_query.message.edit_text(
        f"<b>{EMOJI['stars']} Пополнение\n\n"
        f"Введите сумму пополнения:\n"
        f"<blockquote>{EMOJI['info']} Мин: 1 {EMOJI['stars1']} "
        f"Макс: 10,000 {EMOJI['stars1']}</blockquote>\n\n"
        f"{EMOJI['balance']} Баланс: {fmt_money(balance, ucur)}</b>",
        parse_mode="HTML",
        reply_markup=create_buy_keyboard()
    )

    await state.set_state(PaymentStates.stars_for_amount)


@dp.callback_query(lambda c: c.data == 'withdraw')
async def withdraw_callback(
        callback_query: types.CallbackQuery,
        state: FSMContext
):
    await state.clear()
    await callback_query.message.edit_text(
        f"<b>{EMOJI['withdraw']} Вывод средств\n\n{EMOJI['info']} Выберите способ вывода:</b>",
        parse_mode="HTML",
        reply_markup=create_withdraw_method_keyboard()
    )
    await callback_query.answer()


@dp.callback_query(lambda c: c.data == 'withdraw_stars')
async def withdraw_stars_callback(
        callback_query: types.CallbackQuery,
        state: FSMContext
):
    user = callback_query.from_user
    user_id = user.id
    ucur = await user_currency(user_id)
    if ucur != "stars":
        await callback_query.answer("Смените валюту на Звёзды в настройках (Помощь → Валюта)", show_alert=True)
        return

    if not user.username:
        await callback_query.answer(
            "Для возможности вывода необходимо установить username в профиле",
            show_alert=True
        )
        return

    balance = await get_user_balance(user_id)

    await callback_query.message.edit_text(
        f"<b>{EMOJI['stars']} Вывод звезд\n\n{EMOJI['podarok1']}<i> Вывод звёзд осуществляется через fragment.com</i>\n\n"
        f"Введите сумму вывода:\n"
        f"<blockquote>{EMOJI['info']} Мин: 50 {EMOJI['stars1']} "
        f"Макс: 10,000 {EMOJI['stars1']}</blockquote>\n\n"
        f"{EMOJI['balance']} Баланс: {fmt_money(balance, ucur)}</b>",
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
                        callback_data="back_to_main",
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
    ucur = await user_currency(user_id)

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
    after_balance = round(balance - amount_stars, 2)

    async with connect_db() as db:
        cur = await db.execute(
            "SELECT COALESCE(SUM(mined_stars), 0) FROM mining_history WHERE user_id = ?",
            (user_id,)
        )
        total_mined = (await cur.fetchone())[0] or 0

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
        f"""{EMOJI['da']} <b>Подтверждение вывода\n\n{EMOJI['withdraw']}Сумма: {amount_stars} {EMOJI['stars']}\n\n{EMOJI['balance']} Ваш баланс: {fmt_money(balance, ucur)}\n{EMOJI['refresh']} После вывода: {fmt_money(after_balance, ucur)}\n\n{EMOJI['info']} {amount_stars} {EMOJI['stars']} будут отправлены по вашему username через fragment.com\n\n{EMOJI['voskl']} Вы действительно подтверждаете вывод?</b>""",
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
    ucur = await user_currency(user_id)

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
            f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
            f"└ {EMOJI['withdraw']} Запрошено — {amount_stars} {EMOJI['stars']}</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Закрыть",
                            callback_data="close",
                            icon_custom_emoji_id="5257963315258204021"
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
    amount_stars = int(amount_stars)
    await bot.send_message(
        user_id,
        f"<b>{EMOJI['withdraw']} Заявка на вывод {amount_stars} {EMOJI['stars']} поставлена в очередь\n\n{EMOJI['info']} Не отписывайтесь от спонсоров в течение 24 часов! Если все это время подписки будут сохранены, звёзды автоматически поступят на ваш аккаунт</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Главное меню",
                        callback_data="back_to_main",
                        icon_custom_emoji_id="5257963315258204021"
                    )
                ]
            ]
        )
    )

    now = int(time.time())

    async with connect_db() as db:

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM used_promo_codes
            WHERE user_id = ?
        """, (user_id,))
        total_uses = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COALESCE(SUM(p.amount), 0)
            FROM used_promo_codes u
            JOIN promo_codes p ON u.code = p.code
            WHERE p.type='stars'
            AND u.user_id = ?
        """, (user_id,))
        row = await cur.fetchone()
        stars_amount = row[0] if row else 0

        cur = await db.execute("""
            SELECT COALESCE(SUM(p.amount), 0)
            FROM used_promo_codes u
            JOIN promo_codes p ON u.code = p.code
            WHERE p.type='mining'
            AND u.user_id = ?
        """, (user_id,))
        row = await cur.fetchone()
        global_mining_seconds = row[0] if row else 0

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
                x2_activations,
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

        # +15 минут за каждого реферала, который хотя бы раз запустил майнер
        refs_bonus_seconds = refs_started * 900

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
        x2_activations,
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
    subscription_stats = await format_subscription_stats_block_async(bot, user_id)
    admin_text = f"""
<b>{EMOJI['withdraw']} Новая заявка на вывод</b>

<b>ID:</b> <code>{user_id}</code>
<b>Username:</b> @{username or "отсутствует"}

<b>━━━━━━━━━━━━━━━</b>

<b>{EMOJI['balance']} Баланс — {fmt_money(current_balance, "stars")} (≈ {fmt_usd(current_balance * USD_PER_STAR)})</b>
<b>Запрошено к выводу:</b> {fmt_money(amount_stars, "stars")} (≈ {fmt_usd(amount_stars * USD_PER_STAR)})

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

<b>{EMOJI['speed']} Х2 активаций — {x2_activations} раз</b>

{subscription_stats}

<b>{EMOJI['time']} Майнинг</b>
<b>├ Статус: {'Активен' if is_active else 'Неактивен'}</b>
<b>├ Осталось: <code>{format_duration(int(remaining_seconds))}</code></b>
<b>├ Скорость: {fmt_speed_str(current_speed, "stars")}</b>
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

    user_id = int(user_id)
    amount = int(amount)

    await add_user_withdrawal(
        user_id,
        amount
    )

    async with connect_db() as db:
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
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[])
    )

    user = await bot.get_chat(user_id)

    first_name = user.first_name or f"ID{user.id}"
    if user.username:
        username = f'<a href="tg://user?id={user.id}"><b>{escape(first_name)}</b></a>'
    else:
        username = f"<b>{escape(first_name)}</b>"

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
        f"{EMOJI['podarok1']} <b>Успешный вывод средств!\n\n"
        f"{EMOJI['user']} Пользователь: {username}\n"
        f"{EMOJI['balance']} Сумма: {amount} {EMOJI['stars']}\n\n"
        f"{EMOJI['meshok']} {amount} {EMOJI['stars']} отправлены на аккаунт пользователя "
        f"через fragment.com\n"
        f"<blockquote>{EMOJI['cat']} Хорошая работа!</blockquote></b>"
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


def _crypto_method_meta(method: str):
    if method == "xrocket":
        return EMOJI['xrocket'], "xRocket"
    return EMOJI['cryptobot'], "CryptoBot"


@dp.callback_query(F.data.in_({"cryptobot_withdraw", "xrocket_withdraw"}))
async def crypto_withdraw_start(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    method = "xrocket" if callback_query.data == "xrocket_withdraw" else "cryptobot"
    m_emoji, m_name = _crypto_method_meta(method)
    ucur = await user_currency(user_id)
    if ucur != "usdt":
        await callback_query.answer("Смените валюту на USDT в настройках (Помощь → Валюта)", show_alert=True)
        return

    balance = await get_user_balance(user_id)

    sent = await callback_query.message.edit_text(
        f"<b>{EMOJI['withdraw']} Вывод — {m_emoji} {m_name}\n\n"
        f"Введите сумму вывода в {USDT_EMOJI}:\n"
        f"<blockquote>{EMOJI['info']} Мин: {fmt_usd(MIN_WITHDRAW_USD)} Макс: {fmt_usd(MAX_WITHDRAW_USD)}</blockquote>\n\n"
        f"{EMOJI['balance']} Баланс: {fmt_money(balance, ucur)}</b>",
        parse_mode="HTML",
        reply_markup=create_withdraw_keyboard()
    )
    await state.update_data(withdraw_menu_message_id=sent.message_id, withdraw_method=method)
    await state.set_state(PaymentStates.crypto_for_amount)
    await callback_query.answer()


@dp.message(PaymentStates.crypto_for_amount)
async def process_crypto_amount(message: Message, state: FSMContext):
    user_id = message.from_user.id
    if not message.text:
        return
    data = await state.get_data()
    method = data.get("withdraw_method", "cryptobot")
    ucur = await user_currency(user_id)

    try:
        amount_usd = float(message.text.strip().replace(",", "."))
    except ValueError:
        await withdraw_error(user_id, f"{EMOJI['info']} Введите число (например: 10.5)", message.message_id)
        return

    if amount_usd < MIN_WITHDRAW_USD or amount_usd > MAX_WITHDRAW_USD:
        await withdraw_error(user_id, f"{EMOJI['net']} Сумма от {fmt_usd(MIN_WITHDRAW_USD)} до {fmt_usd(MAX_WITHDRAW_USD)}", message.message_id)
        return

    amount_stars = amount_usd / USD_PER_STAR
    balance = await get_user_balance(user_id)
    if balance < amount_stars:
        await withdraw_error(user_id, f"{EMOJI['net']} Недостаточно средств на балансе", message.message_id)
        return

    await state.update_data(amount_usd=amount_usd, amount_stars=amount_stars)
    after_balance = balance - amount_stars
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Подтвердить", callback_data="confirm_crypto_withdraw",
                             icon_custom_emoji_id="5260416304224936047"),
        InlineKeyboardButton(text="Отменить", callback_data="cancel_crypto_withdraw",
                             icon_custom_emoji_id="5260342697075416641"),
    ]])
    await message.answer(
        f"{EMOJI['da']} <b>Подтверждение вывода\n\n{EMOJI['withdraw']}Сумма: {fmt_usd(amount_usd)}\n"
        f"({EMOJI['balance']} ≈ {amount_stars:.2f} {EMOJI['stars']} по курсу)\n\n"
        f"{EMOJI['balance']} Ваш баланс: {fmt_money(balance, ucur)}\n"
        f"{EMOJI['refresh']} После вывода: {fmt_money(after_balance, ucur)}\n\n"
        f"{EMOJI['voskl']} Вы действительно подтверждаете вывод?</b>",
        parse_mode="HTML", reply_markup=kb)
    await state.set_state(PaymentStates.crypto_waiting_confirm)


@dp.callback_query(F.data == "confirm_crypto_withdraw")
async def confirm_crypto_withdraw(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    data = await state.get_data()
    amount_usd = data.get("amount_usd")
    amount_stars = data.get("amount_stars")
    method = data.get("withdraw_method", "cryptobot")
    if amount_usd is None or amount_stars is None:
        await callback.answer("Ошибка: заявка не найдена", show_alert=True)
        await state.clear()
        return

    m_emoji, m_name = _crypto_method_meta(method)
    await minus_user_balance(user_id, amount_stars)

    menu_id = data.get("withdraw_menu_message_id")
    if menu_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=menu_id)
        except Exception:
            pass
    try:
        await callback.message.delete()
    except Exception:
        pass

    crypto_withdrawals[user_id] = {
        "amount_usd": amount_usd,
        "amount_stars": amount_stars,
        "method": method,
        "admin_message_id": None,
    }

    async with connect_db() as db:
        cur = await db.execute(
            "SELECT username, balance FROM users WHERE user_id = ?", (user_id,))
        urow = await cur.fetchone()
        cur = await db.execute(
            "SELECT COUNT(*) FROM users WHERE referrer_id = ?", (user_id,))
        refs_total = (await cur.fetchone())[0]
        cur = await db.execute(
            "SELECT COALESCE(SUM(mined_stars),0) FROM mining_history WHERE user_id = ?",
            (user_id,))
        total_mined = (await cur.fetchone())[0] or 0

    uname = urow[0] if urow else None
    bal = urow[1] if urow else 0
    admin_text = (
        f"<b>{EMOJI['withdraw']} Новая заявка на вывод — {m_emoji} {m_name}\n\n"
        f"ID: <code>{user_id}</code>\nUsername: @{uname or 'отсутствует'}\n\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"{EMOJI['balance']} Запрошено: {fmt_usd(amount_usd)} "
        f"(≈ {amount_stars:.2f} {EMOJI['stars']})\n"
        f"{EMOJI['balance']} Баланс: <code>{bal:.4f}</code> {EMOJI['stars']}\n\n"
        f"{EMOJI['referals']} Рефералов: <code>{refs_total}</code>\n"
        f"{EMOJI['miner']} Намайнено: <code>{total_mined:.2f}</code> {EMOJI['stars']}</b>"
    )
    admin_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Одобрить", callback_data=f"crypto_accept_{user_id}_{amount_usd:.2f}",
                             icon_custom_emoji_id="5260416304224936047"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"crypto_decline_{user_id}_{amount_usd:.2f}",
                             icon_custom_emoji_id="5260342697075416641"),
    ]])
    msg = await bot.send_message(ADMIN_ID, admin_text, parse_mode="HTML", reply_markup=admin_kb)
    crypto_withdrawals[user_id]["admin_message_id"] = msg.message_id

    await bot.send_message(
        user_id,
        f"<b>{EMOJI['withdraw']} Заявка на вывод {fmt_usd(amount_usd)} ({m_name}) принята в обработку\n\n"
        f"{EMOJI['info']} Администратор рассмотрит её в ближайшее время</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Главное меню", callback_data="back_to_main",
                                 icon_custom_emoji_id="5257963315258204021")]])
    )
    await state.clear()
    await callback.answer("Заявка отправлена")


@dp.callback_query(F.data == "cancel_crypto_withdraw")
async def cancel_crypto_withdraw(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await callback.message.delete()
    menu_id = data.get("withdraw_menu_message_id")
    if menu_id:
        try:
            await bot.edit_message_text(
                f"<b>{EMOJI['withdraw']} Вывод средств\n\n{EMOJI['info']} Выберите способ вывода:</b>",
                chat_id=callback.from_user.id, message_id=menu_id,
                parse_mode="HTML", reply_markup=create_withdraw_method_keyboard())
        except Exception:
            pass
    await state.clear()
    await callback.answer()


@dp.callback_query(F.data.startswith("crypto_accept_"))
async def crypto_accept(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    parts = callback.data.split("_")
    user_id = int(parts[2])
    amount_usd = float(parts[3])
    pend = crypto_withdrawals.get(user_id) or {}
    method = pend.get("method", "cryptobot")
    m_emoji, m_name = _crypto_method_meta(method)

    await state.update_data(
        crypto_user_id=user_id,
        crypto_amount_usd=amount_usd,
        crypto_amount_stars=pend.get("amount_stars", amount_usd / USD_PER_STAR),
        crypto_method=method,
        crypto_admin_message_id=callback.message.message_id,
        crypto_admin_text=callback.message.html_text,
    )
    await state.set_state(PaymentStates.admin_waiting_link)
    await callback.message.edit_text(
        callback.message.html_text + f"\n\n{EMOJI['da']} <b>Одобрено — отправьте чек ссылкой:</b>",
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("crypto_decline_"))
async def crypto_decline(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    parts = callback.data.split("_")
    user_id = int(parts[2])
    pend = crypto_withdrawals.pop(user_id, None)
    if pend:
        async with connect_db() as db:
            await db.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (pend["amount_stars"], user_id))
            await db.commit()
    await callback.message.edit_text(
        callback.message.html_text + f"\n\n{EMOJI['net']} <b>Вывод отклонён, средства возвращены</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[])
    )
    try:
        await bot.send_message(
            user_id,
            f"<b>{EMOJI['net']} Ваша заявка на вывод отклонена, средства возвращены на баланс</b>",
            parse_mode="HTML"
        )
    except Exception:
        pass
    await callback.answer()


@dp.message(PaymentStates.admin_waiting_link)
async def process_admin_link(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    data = await state.get_data()
    user_id = data.get("crypto_user_id")
    amount_usd = data.get("crypto_amount_usd")
    amount_stars = data.get("crypto_amount_stars", 0)
    method = data.get("crypto_method", "cryptobot")
    admin_message_id = data.get("crypto_admin_message_id")
    admin_text = data.get("crypto_admin_text", "")
    if user_id is None:
        await state.clear()
        return

    link = message.text.strip()
    m_emoji, m_name = _crypto_method_meta(method)

    await add_user_withdrawal(user_id, amount_stars)
    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET total_gifts_cost = total_gifts_cost + ? WHERE user_id = ?",
            (amount_stars, user_id))
        await db.commit()
    crypto_withdrawals.pop(user_id, None)

    try:
        await message.delete()
    except Exception:
        pass

    try:
        await bot.edit_message_text(
            chat_id=ADMIN_ID,
            message_id=admin_message_id,
            text=admin_text + f"\n\n{EMOJI['da']} <b>Одобрено</b>\n{EMOJI['link']} Ссылка: {link}",
            parse_mode="HTML"
        )
    except Exception:
        pass

    user_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Активировать чек", url=link, style="success",
                             icon_custom_emoji_id="5431647832748612816")
    ]])
    try:
        await bot.send_message(
            user_id,
            f"<b>{EMOJI['da']} Ваша заявка на вывод {fmt_usd(amount_usd)} ({m_name}) одобрена!\n\n"
            f"{EMOJI['link']} Ссылка для получения средств:</b>",
            parse_mode="HTML",
            reply_markup=user_kb
        )
    except Exception:
        pass
    await state.clear()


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
    await state.clear()
    user_id = query.from_user.id
    ucur = await user_currency(user_id)
    now = int(time.time())
    async with connect_db() as db:
        cur = await db.execute("SELECT is_active, no_sponsors_flag, mine_end_ts FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
    is_active, no_sponsors, mine_end_ts = row if row else (0, 0, 0)

    # Проверяем реальное наличие времени
    actually_active = is_active == 1 and now < mine_end_ts

    if actually_active:
        await show_miner_menu(user_id, query.message)
    elif no_sponsors:
        data = await get_user_miner_data(user_id, now)
        if data:
            balance, base_speed, end_ts, x2_until, active_refs = data
            current_speed = base_speed + active_refs * 0.1
            if now < x2_until: current_speed *= 2
            remaining = max(0, end_ts - now)
            await query.message.edit_text(
                f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {fmt_money(balance, ucur)}\n"
                f"├ {EMOJI['speed']} Скорость — {fmt_speed_str(current_speed, ucur)}\n"
                f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n"
                f"<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code>"
                f"</blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n"
                f"<blockquote>+ 15 минут к работе майнинга\n"
                f"{fmt_ref_bonus(ucur)} пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Продлить майнер", callback_data="start_miner",
                                          icon_custom_emoji_id="5344026935087346880", style="success")],
                    [InlineKeyboardButton(text="Бонус", callback_data="bonus",
                                          icon_custom_emoji_id="5278467510604160626"),
                     InlineKeyboardButton(text="Промокод", callback_data="promo",
                                          icon_custom_emoji_id="5204136981218495781")],
                    [InlineKeyboardButton(text="Топ игроков", callback_data="top",
                                          icon_custom_emoji_id="5280769763398671636"),
                     InlineKeyboardButton(text="Помощь", callback_data="help",
                                          icon_custom_emoji_id="5409181322679706928")],
                    [InlineKeyboardButton(text="Вывести", callback_data="withdraw",
                                          icon_custom_emoji_id="5303257091174068625")]
                ])
            )
    else:
        await show_miner_menu(user_id, query.message)

    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET active_message_id = ? WHERE user_id = ?",
            (query.message.message_id, user_id)
        )
    await query.answer()


# Обработчик нажатия на кнопку "Назад"
@dp.callback_query(lambda c: c.data == 'back')
async def back_to_start(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    await state.clear()
    await show_miner_menu(user_id, callback_query.message)
    await callback_query.answer()


async def minus_user_balance(user_id, amount):
    async with connect_db() as db:
        await db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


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
            # OWN: subscriptions never "completed" - they stay subscribed
            # «Всего» = subscribed + issued, «Активные» = subscribed - unsubscribed + returned
            own_subscribed = await cnt(
                "SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='subscribed' AND link=?", (ident,))
            own_issued = await cnt(
                "SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='issued' AND link=?", (ident,))
            own_unsub_link = await cnt(
                "SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='unsubscribed' AND link=?",
                (ident,))
            own_returned_link = await cnt(
                "SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='returned' AND link=?", (ident,))
            own_total = own_subscribed + own_issued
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
                own_total, active_now, 0, 0, 0, 0,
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


@dp.message(Command("check"))
async def check_sponsors_data(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    ucur = "stars"  # админ-экран — всегда звёзды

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

        await message.answer(
            "Некорректный ID или ссылка."
        )

        return

    async with connect_db() as db:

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
                x2_activations,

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

                unsubscribed_links,

                speed_x2_until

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
        speed,
        miner_with_sponsors,
        miner_without_sponsors,
        x2_with_sponsors,
        x2_without_sponsors,
        x2_activations,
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
        speed_x2_until,
    ) = row

    async with connect_db() as db:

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
            SELECT COALESCE(SUM(mined_stars), 0)
            FROM mining_history
            WHERE user_id = ?
            """,
            (user_id,)
        )

        total_mined = (
                          await cur.fetchone()
                      )[0] or 0

    async with connect_db() as db:

        cur = await db.execute(
            """
            SELECT COUNT(*)
            FROM used_promo_codes
            WHERE user_id = ?
            """,
            (user_id,)
        )

        promo_total = (
            await cur.fetchone()
        )[0]

        cur = await db.execute(
            """
            SELECT COALESCE(SUM(p.amount), 0)
            FROM used_promo_codes u
            JOIN promo_codes p
            ON u.code = p.code
            WHERE p.type='stars'
            AND u.user_id = ?
            """,
            (user_id,)
        )

        row = await cur.fetchone()
        promo_stars = row[0] if row else 0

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
            AND u.user_id = ?
            """,
            (user_id,)
        )

        promo_time = (
            await cur.fetchone()
        )[0]

    now = int(time.time())

    remaining = max(
        0,
        mine_end_ts - now
    )

    ref_bonus_seconds = refs_started * 900

    current_speed = speed + refs_active * 0.1
    if now < (speed_x2_until or 0):
        current_speed *= 2

    earned = total_mined

    subscription_stats = await format_subscription_stats_block_async(bot, user_id)

    text = dedent(
        f"""
<b>{EMOJI['user']} Информация о пользователе</b>

<b>ID:</b> <code>{user_id}</code>
<b>Username:</b> @{username or "отсутствует"}

<b>━━━━━━━━━━━━━━━</b>

<b>{EMOJI['balance']} Баланс — {fmt_money(balance, ucur)}</b>

<b>{EMOJI['referals']} Рефералы</b>
<b>├ Всего приглашено: {refs_total}</b>
<b>├ Запустили майнер: {refs_started}</b>
<b>├ Запускали больше 1 раза: {refs_multi}</b>
<b>├ Активных сейчас: {refs_active}</b>
<b>└ Получено времени: {format_duration(ref_bonus_seconds)}</b>

<b>{EMOJI['miner']} Майнер запускался — {miner_activations} раз</b>
<b>├ Через спонсоров: {miner_with_sponsors}</b>
<b>└ Без спонсоров: {miner_without_sponsors}</b>

<b>{EMOJI['speed']} Х2 активаций — {x2_activations} раз</b>

<b>{EMOJI['time']} Майнинг</b>
<b>├ Статус: {'Активен' if is_active else 'Неактивен'}</b>
<b>├ Осталось: <code>{format_duration(remaining)}</code></b>
<b>├ Скорость: {fmt_speed_str(current_speed, ucur)}</b>
<b>├ Последняя активность: <code>{format_duration(now - last_mine_ts)} назад</code></b>
<b>└ Всего заработано: {total_mined:.4f} {EMOJI['stars']}</b>
<b>├ Всего работал: <code>{format_duration(int(total_mining_seconds))}</code></b>
<b>└ Заработано: {earned:.2f} {EMOJI['stars']}</b>

<b>{EMOJI['podarok1']} Промокоды</b>
<b>├ Всего активаций: {promo_total}</b>
<b>├ Получено времени: {format_duration(int(promo_time))} {EMOJI['time']}</b>
<b>└ Получено звезд: {promo_stars:.0f} {EMOJI['stars']}</b>

{subscription_stats}
"""
    )

    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=create_close_keyboard()
    )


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
                    WHERE (is_active = 1 AND mine_end_ts > ?)
                       OR sponsor_penalty_notified = 1
                       OR sponsors_active > 0
                       OR sponsors_unsubscribed > sponsors_returned
                       OR own_unsubscribed > own_returned
                       OR (own_reward_given = 1 AND own_24h_completed = 0)
                """, (now,))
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
                            pf_unsub_items = [l for l in violation["new_unsubscribed"] if l != OWN_CHANNELS_PENALTY_KEY]
                            own_unsub_items = [l for l in violation["new_unsubscribed"] if
                                               l == OWN_CHANNELS_PENALTY_KEY]
                            active_drop = 0
                            if violation["new_unsubscribed"]:
                                current_links = parse_json_list(sl_json)
                                active_drop = len([l for l in pf_unsub_items if l in current_links])
                            # При штрафе обновляем статусы отписанных ссылок
                            cur = await db.execute("SELECT sponsor_statuses FROM users WHERE user_id = ?", (user_id,))
                            row = await cur.fetchone()
                            statuses_dict = parse_json_dict(row[0]) if row else {}

                            # Помечаем отписанные ссылки как unsubscribed
                            for item in violation["new_unsubscribed"]:
                                if item != OWN_CHANNELS_PENALTY_KEY:
                                    statuses_dict[item] = "unsubscribed"

                            await db.execute("""
                                UPDATE users SET speed_x2_until=0, is_active=0, mine_end_ts=?,
                                    sponsor_checked_until=0, sponsor_action=NULL,
                                    sponsors_unsubscribed=sponsors_unsubscribed+?,
                                    own_unsubscribed=own_unsubscribed+?,
                                    sponsors_active=MAX(0,sponsors_active-?), unsubscribed_links=?,
                                    sponsor_penalty_notified=1, sponsor_statuses=?,
                                    own_active=MAX(0,own_active-?)
                                WHERE user_id=?
                            """, (now, len(pf_unsub_items), len(own_unsub_items), active_drop,
                                  json.dumps(
                                      list(dict.fromkeys(parse_json_list(unsub_json) + violation["new_unsubscribed"])),
                                      ensure_ascii=False),
                                  json.dumps(statuses_dict, ensure_ascii=False),
                                  len(own_unsub_items),
                                  user_id))
                            # Штраф по своим каналам — награда за подписку больше не положена
                            if own_unsub_items:
                                await db.execute("UPDATE users SET own_reward_given=1 WHERE user_id=?", (user_id,))
                                # Записываем отписку в историю
                                for ch in CHANNELS:
                                    task_id = ch.get("task_id", 0)
                                    await db.execute(
                                        "INSERT OR REPLACE INTO own_subscription_history (task_id, user_id, channel_id, action, created_at) VALUES (?, ?, ?, 'unsubscribed', ?)",
                                        (task_id, user_id, ch["chat_id"], now)
                                    )
                                await db.commit()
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
                            # если штраф уже снят через «Проверить» (check_sponsors_background).
                            cur = await db.execute(
                                "SELECT sponsor_penalty_notified, unsubscribed_links FROM users WHERE user_id=?",
                                (user_id,))
                            prow = await cur.fetchone()
                            if prow and prow[0] == 1:
                                unsub_count = parse_json_list(prow[1])
                                if unsub_count:
                                    real_unsub = [l for l in unsub_count if l != OWN_CHANNELS_PENALTY_KEY]
                                    own_unsub = [l for l in unsub_count if l == OWN_CHANNELS_PENALTY_KEY]
                                    # При возвращении подписки обновляем статусы.
                                    # Перечитываем статусы из БД — process_24h_completions могла пометить ссылки "completed".
                                    cur = await db.execute(
                                        "SELECT sponsor_statuses, sponsor_subscribed_at FROM users WHERE user_id=?",
                                        (user_id,))
                                    srow = await cur.fetchone()
                                    statuses_dict = parse_json_dict(srow[0]) if srow else {}
                                    subscribed_at = parse_json_dict(srow[1]) if srow else {}
                                    for item in unsub_count:
                                        if item != OWN_CHANNELS_PENALTY_KEY:
                                            statuses_dict[item] = "subscribed"
                                    # Вернувшиеся спонсоры начинают новый период удержания 24ч:
                                    # иначе старый subscribed_at дал бы награду сразу за возврат.
                                    for item in real_unsub:
                                        subscribed_at[item] = now

                                    await db.execute(
                                        "UPDATE users SET sponsors_returned=sponsors_returned+?, own_returned=own_returned+?, sponsors_active=sponsors_active+?, sponsor_penalty_notified=0, unsubscribed_links='[]', sponsor_statuses=?, sponsor_subscribed_at=? WHERE user_id=?",
                                        (len(real_unsub), len(own_unsub), len(real_unsub),
                                         json.dumps(statuses_dict, ensure_ascii=False),
                                         json.dumps(subscribed_at, ensure_ascii=False), user_id))
                                    if own_unsub:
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
                text=ch["name"], url=ch["url"], icon_custom_emoji_id="5274008024585871702"
            ))
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
    # Отписанные спонсоры (по одному)
    for link in unsub_links:
        keyboard.append([InlineKeyboardButton(
            text="Кликни", url=link, icon_custom_emoji_id="5274008024585871702"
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
        # Sponsor is now a Sponsor dataclass, not dict
        link = sponsor.url if hasattr(sponsor, 'url') else sponsor.get('link', '')
        row.append(
            InlineKeyboardButton(
                text="Кликни",
                url=link, icon_custom_emoji_id="5274008024585871702"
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


async def build_penalty_keyboard(bot, user_id: int, chat_id: int = 0):
    """Собирает клавиатуру штрафа ТОЛЬКО для PiarFlow спонсоров:
    - отписанные спонсоры PiarFlow,
    - новые спонсоры (если PiarFlow их выдал).
    Own-спонсоры НЕ попадают в штрафы — они работают через обязательную подписку (гейт при старте).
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
            text="Кликни", url=link, icon_custom_emoji_id="5274008024585871702"
        ))
    # По 2 кнопки в ряд
    keyboard = [keyboard_flat[i:i + 2] for i in range(0, len(keyboard_flat), 2)]
    keyboard.append([
        InlineKeyboardButton(
            text="Проверить",
            callback_data="piarflow:check", icon_custom_emoji_id="5841383031272641845", style="success"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=keyboard), new_links, unsub_links


# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ========== ADMIN STATES ==========
class AdminStates(StatesGroup):
    broadcast = State()
    ban_user = State()
    check_user = State()
    user_transactions = State()


# ========== FORMATTING HELPERS ==========
_ADMIN_TITLE_EMOJI = {
    "👥": "user", "💰": "profit", "🎮": "game",
    "🎁": "podarok", "🎟": "bonus", "📋": "tasks",
    "🌐": "link", "📊": "stats", "📈": "strelka",
    "🏆": "trophy", "💳": "deposit", "💸": "withdraw",
    "🔗": "referals", "⛏": "miner", "🔥": "fire",
    "⭐": "stars", "💎": "bonus", "⚙️": "info",
    "⚙": "info", "💼": "balance", "📝": "tasks",
    "🧩": "dengi", "🎵": "game", "⚡": "speed",
    "🚀": "speed", "👑": "miner", "☠️": "krest",
}


def _admin_title(title: str) -> str:
    for emo, key in _ADMIN_TITLE_EMOJI.items():
        if emo in title:
            return title.replace(emo, EMOJI.get(key, emo), 1)
    return title


def d(val: int) -> str:
    s = str(val)
    return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""


def fmt_row(label: str, value: str, delta: str = "") -> str:
    return _adm_row(label, value, delta)
def fmt_header(title: str, delta: str = "") -> str:
    return f"<b>{_admin_title(title)}{_adm_d(delta)}</b><br>" if title else ""
def fmt_section(title: str, delta: str, rows: list) -> str:
    return _adm_sec(title, delta, rows)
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

                cur = await db.execute("SELECT COALESCE(SUM(mined_stars),0) FROM mining_history")
                mined = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('mined', ?, date('now'))", (mined,))

                cur = await db.execute("SELECT COALESCE(SUM(miner_activations),0) FROM users")
                miner_activations = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('miner_activations', ?, date('now'))", (miner_activations,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE is_active = 1")
                active_miners = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('active_miners', ?, date('now'))", (active_miners,))

                cur = await db.execute("SELECT COALESCE(SUM(x2_activations),0) FROM users")
                x2_activations = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('x2_activations', ?, date('now'))", (x2_activations,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE x2_activations > 0")
                x2_users = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('x2_users', ?, date('now'))", (x2_users,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_active = 1")
                profile_active = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('profile_active', ?, date('now'))", (profile_active,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE last_profile_bonus > 0")
                profile_received = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('profile_received', ?, date('now'))", (profile_received,))

                cur = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_active = 0 AND last_profile_bonus > 0")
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

                cur = await db.execute("SELECT COALESCE(SUM(pc.amount),0) FROM used_promo_codes upc JOIN promo_codes pc ON pc.code = upc.code WHERE pc.type = 'stars'")
                promo_stars = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('promo_stars', ?, date('now'))", (promo_stars,))

                cur = await db.execute("SELECT COALESCE(SUM(amount),0) FROM promo_codes WHERE type = 'mining' AND activations > 0")
                promo_mining = (await cur.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('promo_mining', ?, date('now'))", (promo_mining,))

                # PiarFlow
                cursor = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action IN ('subscribed','not_counted')")
                pf_total = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_total', ?, date('now'))", (pf_total,))

                cursor = await db.execute("SELECT COALESCE(SUM(sponsors_active),0) FROM users")
                pf_active = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_active', ?, date('now'))", (pf_active,))

                cursor = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='completed'")
                pf_completed = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_completed', ?, date('now'))", (pf_completed,))

                cursor = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='not_counted'")
                pf_not_counted = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_not_counted', ?, date('now'))", (pf_not_counted,))

                cursor = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='unsubscribed'")
                pf_unsub = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_unsub', ?, date('now'))", (pf_unsub,))

                cursor = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='returned'")
                pf_returned = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_returned', ?, date('now'))", (pf_returned,))

                cursor = await db.execute("SELECT COUNT(DISTINCT user_id || '|' || link) FROM subscription_stats WHERE type='piarflow' AND action='unsubscribed_free'")
                pf_unsub_free = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_unsub_free', ?, date('now'))", (pf_unsub_free,))

                cursor = await db.execute("SELECT COALESCE(SUM(sponsors_active_not_counted),0) FROM users")
                pf_active_not_counted = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('pf_active_not_counted', ?, date('now'))", (pf_active_not_counted,))

                # OWN: total = all subscriptions ever issued (subscribed + issued), no "completed" concept for OWN
                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action IN ('subscribed','issued')")
                own_total = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('own_total', ?, date('now'))", (own_total,))

                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='issued'")
                own_views = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('own_views_issued', ?, date('now'))", (own_views,))

                cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE type='own' AND action IN ('subscribed','issued','completed')")
                own_unique = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('own_unique', ?, date('now'))", (own_unique,))

                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='unsubscribed'")
                own_unsub = (await cursor.fetchone())[0] or 0
                await db.execute("INSERT INTO daily_snapshots (metric, value, date) VALUES ('own_unsub', ?, date('now'))", (own_unsub,))

                await db.commit()
        except Exception as e:
            logging.error(f"daily_snapshots_worker error: {e}")
        await asyncio.sleep(3600)  # hourly


# ========== ОПРЕДЕЛЯЕМ СОСТОЯНИЯ ==========
class SpamStates(StatesGroup):
    waiting_for_spam_content = State()
    waiting_for_buttons = State()
    preview_confirmation = State()


# Функция проверки админа
def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID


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
        logger.error(f"Ошибка при создании предпросмотра: {e}")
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
            logger.error(f"Ошибка при отправке пользователю {user_id}: {e}")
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
        logger.error(f"Ошибка при получении пользователей из БД: {e}")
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
        InlineKeyboardButton(text="Пользователи", callback_data="admin_users", icon_custom_emoji_id="5348085180965888383")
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


# ========== ADMIN CALLBACKS ==========

@dp.callback_query(F.data == "admin_stats_menu")
async def admin_stats_menu_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Статистика", callback_data="admin_overview", icon_custom_emoji_id="5258330865674494479"),
        InlineKeyboardButton(text="Пользователи", callback_data="admin_users", icon_custom_emoji_id="5348085180965888383")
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
    await callback_query.answer()


async def get_health_indicator(metric: str, value: float) -> str:
    """Get health indicator emoji based on metric value."""
    if metric == "referral_conversion":
        if value >= 30:
            return EMOJI["yes"]
        elif value >= 15:
            return EMOJI["more"]
        return EMOJI["x"]

    elif metric == "roi":
        if value >= 1.0:
            return EMOJI["yes"]
        elif value >= 0.5:
            return EMOJI["more"]
        return EMOJI["x"]
    return EMOJI["x"]


@dp.callback_query(F.data == "admin_overview")
async def admin_overview_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    total_users_delta, _ = await get_delta("total_users", 1)
    new_day_delta, _ = await get_delta("new_day", 1)
    with_ref_delta, _ = await get_delta("with_ref", 1)
    users_with_tasks_delta, _ = await get_delta("users_with_tasks", 1)
    replenishment_delta, _ = await get_delta("replenishment", 1)
    withdrawal_delta, _ = await get_delta("withdrawal", 1)
    gifts_cost_delta, _ = await get_delta("gifts_cost", 1)
    top_rewards_delta, _ = await get_delta("top_rewards", 1)
    mined_delta, _ = await get_delta("mined", 1)
    miner_activations_delta, _ = await get_delta("miner_activations", 1)
    active_miners_delta, _ = await get_delta("active_miners", 1)
    x2_activations_delta, _ = await get_delta("x2_activations", 1)
    x2_users_delta, _ = await get_delta("x2_users", 1)
    profile_active_delta, _ = await get_delta("profile_active", 1)
    profile_received_delta, _ = await get_delta("profile_received", 1)
    profile_removed_delta, _ = await get_delta("profile_removed", 1)
    profile_returned_delta, _ = await get_delta("profile_returned", 1)
    promo_activations_delta, _ = await get_delta("promo_activations", 1)
    promo_users_delta, _ = await get_delta("promo_users", 1)
    promo_stars_delta, _ = await get_delta("promo_stars", 1)
    promo_mining_delta, _ = await get_delta("promo_mining", 1)
    pf_total_delta, _ = await get_delta("pf_total", 1)
    pf_active_delta, _ = await get_delta("pf_active", 1)
    pf_completed_delta, _ = await get_delta("pf_completed", 1)
    pf_not_counted_delta, _ = await get_delta("pf_not_counted", 1)
    pf_unsub_delta, _ = await get_delta("pf_unsub", 1)
    pf_returned_delta, _ = await get_delta("pf_returned", 1)
    pf_unsub_free_delta, _ = await get_delta("pf_unsub_free", 1)
    pf_active_not_counted_delta, _ = await get_delta("pf_active_not_counted", 1)
    own_total_delta, _ = await get_delta("own_total", 1)
    own_views_delta, _ = await get_delta("own_views_issued", 1)
    own_unique_delta, _ = await get_delta("own_unique", 1)
    own_unsub_delta, _ = await get_delta("own_unsub", 1)
    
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
        ref_percent = (with_ref / total_users * 100) if total_users else 0
        
        cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE (type='piarflow' AND action='completed') OR (type='own' AND action IN ('subscribed', 'issued'))")
        users_with_tasks = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COALESCE(SUM(referals),0) FROM users")
        total_referrals = (await cursor.fetchone())[0] or 0
        
        # Finances
        cursor = await db.execute("SELECT COALESCE(SUM(total_replenishment),0) FROM users")
        replenishment = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(withdrawal),0) FROM users")
        withdrawal = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(total_gifts_cost),0) FROM users")
        gifts_cost = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(stars), 0) FROM top_rewards_log")
        top_rewards = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(mined_stars),0) FROM mining_history")
        mined = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(miner_activations),0) FROM users")
        miner_activations = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_active = 1")
        active_miners = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(x2_activations),0) FROM users")
        x2_activations = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE x2_activations > 0")
        x2_users = (await cursor.fetchone())[0] or 0
        
        # Profile bonus
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_active = 1")
        profile_active = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE last_profile_bonus > 0")
        profile_received = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_active = 0 AND last_profile_bonus > 0")
        profile_removed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_returned = 1")
        profile_returned = (await cursor.fetchone())[0] or 0
        
        # Promo codes
        cursor = await db.execute("SELECT COUNT(*) FROM used_promo_codes")
        promo_activations = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM used_promo_codes")
        promo_users = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(pc.amount),0) FROM used_promo_codes upc JOIN promo_codes pc ON pc.code = upc.code WHERE pc.type = 'stars'")
        promo_stars = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(amount),0) FROM promo_codes WHERE type = 'mining' AND activations > 0")
        promo_mining = (await cursor.fetchone())[0] or 0
        
        # Спонсоры: единый слой метрик sponsors_core.stats
        pfm = await piarflow_metrics(sponsor_integration)
        lm = await local_metrics(db)
        om = await own_core.own_metrics("miner")
        own_total, own_views_issued, own_unique = om["subs"], lm["own_issued"], om["unique"]
        pf_sold_subs, pf_completed = pfm["sold_subs"], pfm["counted"]
        pf_views_issued, pf_unique = lm["pf_issued"], lm["pf_unique"]
        pf_earned, pf_available = pfm["earned"], pfm["available"]
        piarflow_bot = {"earned": pfm["earned"]}

        cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='piarflow' AND action IN ('subscribed', 'issued') AND date(created_at) = date('now')")
        pf_subs_24h = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='unsubscribed'")
        own_unsub = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='returned'")
        own_returned = (await cursor.fetchone())[0] or 0
    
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
        fmt_row('Конверсия', f'{ref_percent:.1f}%'),
        fmt_row('Выполнили задание', f'{users_with_tasks:,}', str(users_with_tasks_delta)),
        fmt_row('Всего рефералов', f'{total_referrals:,}'),
    ])
    
# Add sponsor earnings (all services) to total_earnings
    from sponsors_core.stats import sponsors_earned
    _earned_map = await sponsors_earned(sponsor_integration, "miner")
    sponsor_earned = sum(_earned_map.values())
    net_profit = sponsor_earned - withdrawal

    sec_finance = fmt_section('💰 Финансы', '', [
        fmt_row('Заработано', f'{sponsor_earned:,.2f}₽'),
        fmt_row('Выведено', f'{withdrawal:,} {EMOJI["stars"]}', str(withdrawal_delta)),
        fmt_row('Чистая прибыль', f'{net_profit:,.2f}₽'),
    ])
    
    sec_miner = fmt_section(f'{EMOJI["miner"]} МАЙНЕР', str(active_miners_delta + miner_activations_delta), [
        fmt_row('Активно', f'{active_miners:,}', str(active_miners_delta)),
        fmt_row('Всего запусков', f'{miner_activations:,}', str(miner_activations_delta)),
        fmt_row('Заработано', f'{mined:.4f} {EMOJI["stars"]}', str(mined_delta)),
    ])
    
    sec_x2 = fmt_section(f'{EMOJI["speed"]} Х2', str(x2_users_delta + x2_activations_delta), [
        fmt_row('Пользователей', f'{x2_users:,}', str(x2_users_delta)),
        fmt_row('Активаций', f'{x2_activations:,}', str(x2_activations_delta)),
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
        fmt_row('Mining', f'{promo_mining:,}с', str(promo_mining_delta)),
    ])
    
    # OWN + PIARFLOW sponsor summary (same format as admin_sponsors)
    own_total_delta, _ = await get_delta("own_total", 1)
    pf_subs_total_delta, _ = await get_delta("pf_subs_completed", 1)
    
    sec_own = fmt_section('📋 Обязательные подписки', str(own_total_delta), [
        fmt_row('Подписок', f'{own_total:,}'),
        fmt_row('Выдано спонсоров', f'{own_views_issued:,}'),
        fmt_row('Уникальных юзеров', f'{own_unique:,}'),
    ])

    pool = await pool_metrics("miner")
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
        f"{sec_miner}\n\n"
        f"{sec_x2}\n\n"
        f"{sec_profile}\n\n"
        f"{sec_promo}\n\n"
        f"{sec_own}\n\n"
        f"{sec_pf}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_overview", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_users")
async def admin_users_callback(callback_query: CallbackQuery):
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
        
        cursor = await db.execute("SELECT COALESCE(SUM(mined_stars),0) FROM mining_history")
        total_mined = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(miner_activations),0) FROM users")
        total_miner_activations = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_active = 1")
        active_miners = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE x2_activations > 0")
        x2_users = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE profile_bonus_active = 1")
        profile_active = (await cursor.fetchone())[0] or 0
    
    ref_percent = (with_ref / total_users * 100) if total_users else 0
    
    sec_users = fmt_section('👥 ПОЛЬЗОВАТЕЛИ', '', [
        fmt_row('Всего пользователей', f'{total_users:,}'),
        fmt_row('За 24ч', f'{new_day:,}'),
        fmt_row('За 30 дн', f'{new_month:,}'),
        fmt_row('По рефке', f'{with_ref:,} ({ref_percent:.2f}%)'),
        fmt_row('Выполнили задание', f'{users_with_tasks:,}'),
        fmt_row('Всего рефералов', f'{total_refs:,}'),
    ])
    sec_finance = fmt_section('💰 ФИНАНСЫ', '', [
        fmt_row('Общий баланс', f'{total_balance:,.4f} {EMOJI["stars"]}'),
        fmt_row('Пополнения', f'{total_replenishment:,} {EMOJI["stars"]}'),
        fmt_row('Выводы', f'{total_withdrawal:,} {EMOJI["stars"]}'),
        fmt_row('Намайнено', f'{total_mined:.4f} {EMOJI["stars"]}'),
    ])
    sec_miner = fmt_section('⛏ МАЙНЕР', '', [
        fmt_row('Запусков майнер', f'{total_miner_activations:,}'),
        fmt_row('Активных майнеров', f'{active_miners:,}'),
        fmt_row('X2 пользователей', f'{x2_users:,}'),
    ])
    sec_profile = fmt_section('🎁 ПРИПИСКА', '', [
        fmt_row('Приписка активно', f'{profile_active:,}'),
    ])

    text = f"<b>{EMOJI['user']} Пользователи</b>\n\n{sec_users}\n\n{sec_finance}\n\n{sec_miner}\n\n{sec_profile}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_check_user")
async def admin_check_user_callback(callback_query: CallbackQuery, state: FSMContext):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await state.set_state(AdminStates.check_user)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_users", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message,
        f"<b>{EMOJI['user']} Проверка пользователя</b>\n\n"
        "Пришлите ID пользователя для просмотра подробной статистики.",
        kb, parse_mode='HTML')
    await callback_query.answer()


@dp.message(AdminStates.check_user)
async def process_check_user(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    try:
        target_id = int(message.text.strip())
    except:
        await message.answer("Некорректный ID.")
        await state.clear()
        return
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT username, balance, total_replenishment, withdrawal, total_gifts_cost,
                   is_active, miner_activations, x2_activations, profile_bonus_active,
                   last_profile_bonus, referals, registration_date
            FROM users WHERE user_id = ?
        """, (target_id,))
        row = await cursor.fetchone()
    
    if not row:
        await message.answer("Пользователь не найден.")
        await state.clear()
        return
    
    (username, balance, total_replenishment, withdrawal, total_gifts_cost,
     is_active, miner_activations, x2_activations, profile_bonus_active,
     last_profile_bonus, referals, registration_date) = row

    subscription_stats = await format_subscription_stats_block_async(message.bot, target_id)

    text = (
        f"<b>{EMOJI['user']} Пользователь</b>\n\n"
        f"<b>ID:</b> <code>{target_id}</code>\n"
        f"<b>Username:</b> @{username or 'отсутствует'}\n"
        f"<b>Регистрация:</b> {registration_date}\n\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"<b>{EMOJI['balance']} Баланс — {balance or 0} {EMOJI['stars']}</b>\n\n"
        f"<b>{EMOJI['miner']} Майнер</b>\n"
        f"├ Активен: {'Да' if is_active else 'Нет'}\n"
        f"├ Запусков: {miner_activations}\n"
        f"└ Х2 активаций: {x2_activations}\n\n"
        f"<b>{EMOJI['bonus']} Приписка</b>\n"
        f"├ Активна: {'Да' if profile_bonus_active else 'Нет'}\n"
        f"└ Последняя: {last_profile_bonus}\n\n"
        f"<b>{EMOJI['deposit']} Финансы</b>\n"
        f"├ Пополнения: {total_replenishment or 0}\n"
        f"├ Выводы: {withdrawal or 0}\n"
        f"└ Выигрыши: {total_gifts_cost or 0}\n\n"
        f"<b>{EMOJI['referals']} Рефералы</b>\n"
        f"└ Приглашено: {referals or 0}\n\n"
        f"{subscription_stats}"
    )
    
    await message.answer(text, parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "admin_content")
async def admin_content_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        cursor = await db.execute("SELECT COUNT(*) FROM mining_history")
        total_mining_sessions = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(mined_stars),0) FROM mining_history")
        total_mined = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM promo_codes WHERE activations > 0")
        active_promos = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM used_promo_codes")
        promo_uses = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COALESCE(SUM(pc.amount),0) FROM used_promo_codes upc JOIN promo_codes pc ON pc.code = upc.code WHERE pc.type = 'stars'")
        promo_stars_issued = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COALESCE(SUM(pc.amount),0) FROM used_promo_codes upc JOIN promo_codes pc ON pc.code = upc.code WHERE pc.type = 'mining'")
        promo_mining_issued = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(stars), 0) FROM top_rewards_log")
        top_rewards = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM top_rewards_log")
        top_rewards_count = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(miner_activations),0) FROM users")
        miner_activations = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(x2_activations),0) FROM users")
        x2_activations = (await cursor.fetchone())[0] or 0
    sec_miner = fmt_section(f'{EMOJI["miner"]} МАЙНИНГ', '', [
        fmt_row('Сессий', f'{total_mining_sessions:,}'),
        fmt_row('Заработано', f'{total_mined:.4f} {EMOJI["stars"]}'),
        fmt_row('Запусков майнер', f'{miner_activations:,}'),
    ])
    
    sec_x2 = fmt_section(f'{EMOJI["speed"]} Х2', '', [
        fmt_row('Активаций', f'{x2_activations:,}'),
    ])
    
    sec_promo = fmt_section('🎟 ПРОМОКОДЫ', '', [
        fmt_row('Активных', f'{active_promos:,}'),
        fmt_row('Использований', f'{promo_uses:,}'),
        fmt_row('Выдано звезд', f'{promo_stars_issued:,} {EMOJI["stars"]}'),
        fmt_row('Выдано времени', format_duration(promo_mining_issued)),
    ])

    sec_top = fmt_section('🏆 ТОП НАГРАДЫ', '', [
        fmt_row('Выдано звезд', f'{top_rewards:,} {EMOJI["stars"]}'),
        fmt_row('Записей в логе', f'{top_rewards_count:,}'),
    ])

    text = (
        f"<b>{EMOJI['stats']} Контент</b>\n\n"
        f"{sec_miner}\n\n"
        f"{sec_x2}\n\n"
        f"{sec_promo}\n\n"
        f"{sec_top}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_content", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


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
        
        cursor = await db.execute("SELECT COALESCE(SUM(ref_earned),0) FROM users")
        total_ref_earned = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE referals > 0")
        users_with_refs = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("""
            SELECT COALESCE(SUM(u.total_gifts_cost),0) 
            FROM users u WHERE u.referrer_id > 0
        """)
        referral_revenue = (await cursor.fetchone())[0] or 0
        
        roi = (referral_revenue / total_invited) if total_invited > 0 else 0
        
        cursor = await db.execute("""
            SELECT user_id, username, referals, ref_earned
            FROM users WHERE referals > 0 ORDER BY ref_earned DESC, referals DESC LIMIT 30
        """)
        top_refs = await cursor.fetchall()
    
    conversion = (total_ref_earned / total_invited * 100) if total_invited > 0 else 0
    ref_health = await get_health_indicator("referral_conversion", conversion)
    
    sec_stats = fmt_section('📊 ОБЩАЯ СТАТИСТИКА', str(total_invited_delta), [
        fmt_row('Приглашено', f'{total_invited:,}'),
        fmt_row('Заработано рефоводами', f'{total_ref_earned:,} {EMOJI["stars"]}'),
        fmt_row('Рефоводов', f'{users_with_refs:,}'),
        fmt_row('Конверсия', f'{conversion:.2f}%'),
    ])
    
    sec_roi = fmt_section('📈 ROI', '', [
        fmt_row('Выручка', f'{referral_revenue:,} {EMOJI["stars"]}'),
        fmt_row('ROI/инвайт', f'{roi:.2f} {EMOJI["stars"]}'),
    ])
    
    top_lines = []
    if top_refs:
        for i, (uid, uname, invited, earned) in enumerate(top_refs, 1):
            name = uname or f"ID{uid}"
            top_lines.append(fmt_row(f'{i}. @{name}', f'{invited}инв {earned:,}{EMOJI["stars"]}'))
    else:
        top_lines.append(fmt_row('Нет данных', ''))
    
    sec_top = fmt_section('🏆 ТОП-30 РЕФОВОДОВ', '', top_lines)
    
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
    mined_delta, _ = await get_delta("mined", 1)
    promo_stars_delta, _ = await get_delta("promo_stars", 1)
    promo_mining_delta, _ = await get_delta("promo_mining", 1)
    
    async with connect_db() as db:
        cursor = await db.execute("SELECT COALESCE(SUM(total_replenishment),0) FROM users")
        total_replenishment = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(withdrawal),0) FROM users")
        total_withdrawal = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(total_gifts_cost),0) FROM users")
        total_gifts_cost = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(stars), 0) FROM top_rewards_log")
        total_top_rewards = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(mined_stars),0) FROM mining_history")
        total_mined = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COALESCE(SUM(pc.amount),0) FROM used_promo_codes upc JOIN promo_codes pc ON pc.code = upc.code WHERE pc.type = 'stars'")
        total_promo_stars = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COALESCE(SUM(pc.amount),0) FROM used_promo_codes upc JOIN promo_codes pc ON pc.code = upc.code WHERE pc.type = 'mining'")
        total_promo_mining = (await cursor.fetchone())[0] or 0

    
    earned_map = await sponsors_earned(sponsor_integration, "miner")
    sponsor_earned_total = sum(earned_map.values())

    # Owner's profit: deposits + sponsor earnings - withdrawals
    owner_revenue = total_replenishment + sponsor_earned_total
    owner_expenses = total_withdrawal
    net_profit = owner_revenue - owner_expenses

    rev_rows = [fmt_row('Пополнения', f'{total_replenishment:,} {EMOJI["stars"]}')]
    for svc in ("piarflow", "flyer", "subgram", "mgram", "tgrass", "trafsly", "traffy", "botohub", "linkni"):
        rev_rows.append(fmt_row(svc.upper(), f'{earned_map.get(svc, 0):,.2f} {EMOJI["stars"]}'))
    rev_rows.append(fmt_row('Итого', f'{owner_revenue:,.2f} {EMOJI["stars"]}'))
    sec_revenue = fmt_section('💳 ДОХОД (ЗА ВСЕ ВРЕМЯ)', '', rev_rows)

    sec_expenses = fmt_section('💸 РАСХОД', '', [
        fmt_row('Выводы', f'{total_withdrawal:,} {EMOJI["stars"]}'),
        fmt_row('Итого', f'{owner_expenses:,.2f} {EMOJI["stars"]}'),
    ])

    sec_profit = fmt_section('💰 ПРИБЫЛЬ', '', [
        fmt_row('Итого', f'{net_profit:,.2f} {EMOJI["stars"]}'),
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
    
    await callback_query.answer()
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Майнер", callback_data="admin_tops_miner", icon_custom_emoji_id="5280769763398671636"),
        InlineKeyboardButton(text="Рефы", callback_data="admin_tops_refs", icon_custom_emoji_id="5258513401784573443")
    )
    kb.row(
        InlineKeyboardButton(text="Заработок", callback_data="admin_tops_earnings", icon_custom_emoji_id="5280769763398671636"),
        InlineKeyboardButton(text="X2", callback_data="admin_tops_x2", icon_custom_emoji_id="5280769763398671636")
    )
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    text = f"<b>{EMOJI['kubok']} Топы</b>\n\nВыберите категорию:"
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_tops_miner")
async def admin_tops_miner_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT u.user_id, u.username, SUM(m.mined_stars) AS mined
            FROM mining_history m
            JOIN users u ON u.user_id = m.user_id
            GROUP BY m.user_id
            ORDER BY mined DESC LIMIT 30
        """)
        top_miner = await cursor.fetchall()
    
    miner_rows = []
    if top_miner:
        for i, (uid, uname, mined) in enumerate(top_miner, 1):
            name = uname or f"ID{uid}"
            miner_rows.append(fmt_row(f'{i}. @{name}', f'{mined:.4f} {EMOJI["stars"]}'))
    else:
        miner_rows.append(fmt_row('Нет данных', ''))
    
    sec_miner = fmt_section(f'{EMOJI["miner"]} ТОП ПО МАЙНИНГУ', '', miner_rows)
    
    text = f"<b>{EMOJI['kubok']} Топ-30: Майнер</b>\n\n{sec_miner}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_tops_miner", icon_custom_emoji_id="5348235921433080508"))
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
            SELECT u.user_id, u.username, u.referals,
                   (SELECT COUNT(*) FROM users r
                    WHERE r.referrer_id = u.user_id AND r.miner_activations >= 1) AS act
            FROM users u
            WHERE u.referals > 0
            ORDER BY act DESC, u.referals DESC LIMIT 30
        """)
        top_refs = await cursor.fetchall()
    
    ref_rows = []
    if top_refs:
        for i, (uid, uname, invited, act) in enumerate(top_refs, 1):
            name = uname or f"ID{uid}"
            ref_rows.append(fmt_row(f'{i}. @{name}', f'{act} акт / {invited} инв'))
    else:
        ref_rows.append(fmt_row('Нет данных', ''))
    
    sec_refs = fmt_section(f'{EMOJI["referals"]} ТОП ПО РЕФАМ', '', ref_rows)
    
    text = f"<b>{EMOJI['kubok']} Топ-30: Рефы</b>\n\n{sec_refs}"
    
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
        cursor = await db.execute("""
            SELECT u.user_id, u.username,
                   u.total_gifts_cost
                   + COALESCE((SELECT COALESCE(SUM(pc.amount), 0) FROM used_promo_codes upc
                               JOIN promo_codes pc ON pc.code = upc.code
                               WHERE upc.user_id = u.user_id AND pc.type = 'stars'), 0)
                   + COALESCE((SELECT COALESCE(SUM(t.stars), 0) FROM top_rewards_log t WHERE t.user_id = u.user_id), 0)
                   + COALESCE((SELECT COALESCE(SUM(m.mined_stars), 0) FROM mining_history m WHERE m.user_id = u.user_id), 0) AS earned
            FROM users u
            WHERE u.total_gifts_cost > 0
               OR EXISTS (SELECT 1 FROM used_promo_codes upc
                          JOIN promo_codes pc ON pc.code = upc.code
                          WHERE upc.user_id = u.user_id AND pc.type = 'stars')
               OR EXISTS (SELECT 1 FROM top_rewards_log t WHERE t.user_id = u.user_id)
               OR EXISTS (SELECT 1 FROM mining_history m WHERE m.user_id = u.user_id AND m.mined_stars > 0)
        """)
        all_earnings = await cursor.fetchall()
    
    earn_rows = []
    filtered = [(r[0], r[1], r[2]) for r in all_earnings if r[2] > 0]
    filtered.sort(key=lambda x: x[2], reverse=True)
    
    for i, (uid, uname, earned) in enumerate(filtered[:30], 1):
        name = uname or f"ID{uid}"
        earn_rows.append(fmt_row(f'{i}. @{name}', f'{earned:.4f} {EMOJI["stars"]}'))
    
    if not earn_rows:
        earn_rows.append(fmt_row('Нет данных', ''))
    
    sec_earnings = fmt_section(f'{EMOJI["money1"]} ТОП ПО ЗАРАБОТКУ', '', earn_rows)
    
    text = f"<b>{EMOJI['kubok']} Топ-30: Заработок</b>\n\n{sec_earnings}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_tops_earnings", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_tops_x2")
async def admin_tops_x2_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT user_id, username, x2_activations
            FROM users WHERE x2_activations > 0 ORDER BY x2_activations DESC LIMIT 30
        """)
        top_x2 = await cursor.fetchall()
    
    x2_rows = []
    if top_x2:
        for i, (uid, uname, acts) in enumerate(top_x2, 1):
            name = uname or f"ID{uid}"
            x2_rows.append(fmt_row(f'{i}. @{name}', f'{acts}'))
    else:
        x2_rows.append(fmt_row('Нет данных', ''))
    
    sec_x2 = fmt_section(f'{EMOJI["speed"]} ТОП ПО X2', '', x2_rows)
    
    text = f"<b>{EMOJI['kubok']} Топ-30: X2</b>\n\n{sec_x2}"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Обновить", callback_data="admin_tops_x2", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_bonus")
async def admin_bonus_callback(callback_query: CallbackQuery):
    """Detailed activity bonus statistics"""
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    async with connect_db() as db:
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
    om = await own_core.own_metrics("miner")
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

    pool = await pool_metrics("miner")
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


@dp.callback_query(F.data == "admin_moderation")
async def admin_moderation_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.answer()
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Проверить юзера", callback_data="admin_check_user", icon_custom_emoji_id="5258011929993026890"),
        InlineKeyboardButton(text="Рассылка", callback_data="admin_broadcast")
    )
    kb.row(
        InlineKeyboardButton(text="Промокоды", callback_data="admin_promo", icon_custom_emoji_id="5278467510604160626")
    )
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    text = f"<b>{EMOJI['krest']} Модерация</b>\n\nВыберите действие:"
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_callback(callback_query: CallbackQuery, state: FSMContext):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await state.set_state(AdminStates.broadcast)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message,
        f"<b>{EMOJI['tg']} Рассылка</b>\n\n"
        "Отправьте сообщение для рассылки (поддерживается HTML, медиа).\n\n"
        "• <code><b>жирный</b></code>\n"
        "• <code><i>курсив</i></code>\n"
        "• <code><u>подчеркнутый</u></code>\n"
        "• <code><code>код</code></code>\n"
        "• <code><a href='ссылка'>текст</a></code>\n"
        "• <code><tg-emoji emoji-id=\"ID\">эмоция</tg-emoji></code>\n\n"
        f"{EMOJI['krest']} Для отмены: /cancel",
        kb, parse_mode='HTML')
    await callback_query.answer()


@dp.message(AdminStates.broadcast)
async def process_broadcast(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    await state.clear()
    
    async with connect_db() as db:
        cursor = await db.execute("SELECT user_id FROM users")
        users = await cursor.fetchall()
    
    sent = 0
    failed = 0
    for (uid,) in users:
        try:
            if message.photo:
                await bot.send_photo(uid, message.photo[-1].file_id, caption=message.html_text, parse_mode='HTML')
            elif message.video:
                await bot.send_video(uid, message.video.file_id, caption=message.html_text, parse_mode='HTML')
            elif message.animation:
                await bot.send_animation(uid, message.animation.file_id, caption=message.html_text, parse_mode='HTML')
            elif message.document:
                await bot.send_document(uid, message.document.file_id, caption=message.html_text, parse_mode='HTML')
            else:
                await bot.send_message(uid, message.html_text, parse_mode='HTML')
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)  # rate limit
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366"))
    
    await message.answer(
        f"<b>{EMOJI['tg']} Рассылка завершена</b>\n\n"
        f"✅ Успешно: {sent}\n"
        f"❌ Ошибок: {failed}",
        reply_markup=kb.as_markup(), parse_mode='HTML'
    )


@dp.callback_query(F.data == "admin_promo")
async def admin_promo_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    async with connect_db() as db:
        cursor = await db.execute("""
            SELECT code, type, amount, activations, created_at
            FROM promo_codes ORDER BY created_at DESC LIMIT 20
        """)
        promos = await cursor.fetchall()
    
    promo_lines = []
    if promos:
        for code, ptype, amount, acts, created in promos:
            reward = f"{amount} {EMOJI['stars']}" if ptype == "stars" else f"{amount}с"
            promo_lines.append(fmt_row(f'<code>{code}</code>', f'{ptype} | {reward} | {acts} ост.'))
    else:
        promo_lines.append(fmt_row('Нет промокодов', ''))
    
    sec_promo = fmt_section('🎟 ПРОМОКОДЫ', '', promo_lines)
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Создать", callback_data="admin_promo_create", icon_custom_emoji_id="5278467510604160626"),
        InlineKeyboardButton(text="Обновить", callback_data="admin_promo", icon_custom_emoji_id="5348235921433080508")
    )
    kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366"))
    
    text = f"<b>{EMOJI['podarok1']} Промокоды</b>\n\n{sec_promo}"
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_promo_create")
async def admin_promo_create_callback(callback_query: CallbackQuery, state: FSMContext):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await state.set_state(AdminStates.user_transactions)
    await state.update_data(promo_step='type')
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Отмена", callback_data="admin_promo", icon_custom_emoji_id="5278467510604160626"))
    
    await edit_active_message(callback_query.message,
        f"<b>{EMOJI['podarok1']} Создание промокода</b>\n\n"
        "Шаг 1/3: Выберите тип награды\n\n"
        "Отправьте: <code>stars</code> или <code>mining</code>",
        kb, parse_mode='HTML')
    await callback_query.answer()


@dp.message(AdminStates.user_transactions)
async def process_promo_create(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    data = await state.get_data()
    step = data.get('promo_step')
    
    if step == 'type':
        ptype = message.text.strip().lower()
        if ptype not in ('stars', 'mining'):
            await message.answer("Тип должен быть: stars или mining")
            return
        await state.update_data(promo_type=ptype, promo_step='amount')
        await message.answer(f"Тип: {ptype}\n\nШаг 2/3: Введите количество (звезды или секунды майнинга)")
    
    elif step == 'amount':
        try:
            amount = int(message.text.strip())
            if amount <= 0:
                raise ValueError
        except:
            await message.answer("Некорректное количество")
            return
        await state.update_data(promo_amount=amount, promo_step='activations')
        await message.answer(f"Количество: {amount}\n\nШаг 3/3: Введите количество активаций (лимит использований)")
    
    elif step == 'activations':
        try:
            activations = int(message.text.strip())
            if activations <= 0:
                raise ValueError
        except:
            await message.answer("Некорректное количество активаций")
            return
        
        promo_data = await state.get_data()
        ptype = promo_data['promo_type']
        amount = promo_data['promo_amount']
        
        # Generate code
        import secrets
        code = secrets.token_urlsafe(8)
        
        async with connect_db() as db:
            await db.execute("""
                INSERT INTO promo_codes (code, type, amount, activations, created_at)
                VALUES (?, ?, ?, ?, datetime('now'))
            """, (code, ptype, amount, activations))
            await db.commit()
        
        await state.clear()
        
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text="Назад", callback_data="admin_promo", icon_custom_emoji_id="5346005218498749366"))
        
        reward = f"{amount} {EMOJI['stars']}" if ptype == "stars" else f"{amount}с"
        await message.answer(
            f"<b>{EMOJI['yes']} Промокод создан</b>\n\n"
            f"<b>Код:</b> <code>{code}</code>\n"
            f"<b>Тип:</b> {ptype}\n"
            f"<b>Награда:</b> {reward}\n"
            f"<b>Активаций:</b> {activations}",
            reply_markup=kb.as_markup(), parse_mode='HTML'
        )


@dp.callback_query(F.data == "close_message")
async def close_message_callback(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет доступа", show_alert=True)
        return
    
    await callback_query.message.delete()
    await callback_query.answer()


@dp.message(Command("promo_stats"))
async def promo_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    async with connect_db() as db:

        async def get_value(query, params=()):
            cur = await db.execute(query, params)
            result = await cur.fetchone()
            return result[0] if result and result[0] is not None else 0

        # всего промокодов
        total_promos = await get_value("""
            SELECT COUNT(*)
            FROM promo_codes
        """)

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
        total_uses = await get_value("""
            SELECT COUNT(*)
            FROM used_promo_codes
        """)

        # уникальные пользователи
        total_users = await get_value("""
            SELECT COUNT(DISTINCT user_id)
            FROM used_promo_codes
        """)

        # выдано звезд по промокодам
        promo_stars = await get_value("""
            SELECT COALESCE(SUM(pc.amount), 0)
            FROM used_promo_codes upc
            JOIN promo_codes pc ON pc.code = upc.code
            WHERE pc.type = 'stars'
        """)

        # выдано времени майнинга
        promo_mining = await get_value("""
            SELECT COALESCE(SUM(amount), 0)
            FROM promo_codes
            WHERE type = 'mining'
            AND activations > 0
        """)

        # Награды за топ игроков (фактические выплаты из журнала)
        top_rewards = await get_value("""
            SELECT COALESCE(SUM(stars), 0)
            FROM top_rewards_log
        """)

        # Статистика бонуса за активность
        activity_bonus_users = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE activity_bonus_max_claimed > 0
        """)

        activity_bonus_total = await get_value("""
            SELECT COALESCE(SUM(activity_bonus_claimed), 0)
            FROM users
        """)

        activity_bonus_max_streak = await get_value("""
            SELECT COALESCE(MAX(activity_streak), 0)
            FROM users
        """)

        # Распределение по дням серии: день N — те, кто забрал бонус на серии >= N
        streak_distribution = {}
        for day in range(1, 8):
            count = await get_value(f"""
                SELECT COUNT(*)
                FROM users
                WHERE activity_bonus_max_claimed >= {day}
            """)
            streak_distribution[day] = count

        streak_7_plus = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE activity_bonus_max_claimed >= 7
        """)

        text = (
            f"<b>{EMOJI['stats']} СТАТИСТИКА ПРОМОКОДОВ\n\n"

            f"{EMOJI['podarok1']} ПРОМОКОДЫ\n"
            f"├ Всего создано: {total_promos}\n"
            f"└ Всего активаций: {total_uses}\n\n"

            f"{EMOJI['stars']} ЗВЁЗДЫ\n"
            f"└ Выдано: {promo_stars} {EMOJI['stars']}\n\n"

            f"{EMOJI['time']} ВРЕМЯ МАЙНИНГА\n"
            f"└ Выдано: {format_duration(int(promo_mining))}\n\n"

            f"{EMOJI['kubok']} НАГРАДЫ ЗА ТОП\n"
            f"└ Выдано реальным игрокам: {top_rewards} {EMOJI['stars']}\n\n"

            f"{EMOJI['bonus']} БОНУС ЗА АКТИВНОСТЬ\n"
            f"├ Получили хотя бы раз: {activity_bonus_users}\n"
            f"├ Всего получено минут: {activity_bonus_total}\n"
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
                    reward = f"{format_duration(int(amount))}"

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


@dp.message(Command("id"))
async def id(message: Message):
    for channel in CHANNELS:
        try:
            if not _is_own_channel_id(channel.get("chat_id")):
                await message.answer(
                    f"{channel['chat_id']}\nбот-спонсор (проверка по @username)"
                )
                continue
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
# Кэш ботов на сегодня
daily_top_bots_cache_miner: dict = {}
TOP_REWARDS_MINER = {1: 100, 2: 75, 3: 50, 4: 25, 5: 15}
TOP_REWARD_CATEGORIES_MINER = {"tasks", "refs"}

MY_TOP_ACCOUNTS_MINER = {
    "fxcklnv": 1,
    "flippes": 2,
    "mmqqqas": 3
}

# Имена ботов для отображения в топе и в розыгрыше (кликабельные ссылки)
MY_TOP_ACCOUNTS_MINER_NAMES = {
    "fxcklnv": "Supp",
    "flippes": "What?",
    "mmqqqas": "хуесос",
}


def _generate_bot_name_miner(seed: int) -> str:
    names = ["CryptoKing", "StarLord", "MoonWalker", "NeonFlex", "PixelMaster",
             "TurboX", "ZigZag", "FrostByte", "ShadowWin", "LuckyCharm",
             "BlazeIt", "RocketMan", "NinjaStar", "GhostPlay", "DiamondDog"]
    return names[seed % len(names)]


async def _build_leaderboard_miner(db, cat: str, period: str = "week", viewer_id: int = None):
    now = datetime.now(MOSCOW_TZ)

    if period == "today":
        # Сутки топа — сброс каждый день в 00:00 МСК
        start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        # Неделя топа — сброс каждую пятницу в 00:00 МСК
        d = now.date()
        friday = d - timedelta(days=(d.weekday() - 4) % 7)
        start_dt = datetime(friday.year, friday.month, friday.day, 0, 0, 0, tzinfo=MOSCOW_TZ)
    elif period == "month":
        # Месяц топа — сброс каждое 1-е число месяца в 00:00 МСК
        start_dt = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else:  # all
        start_dt = now.replace(year=1970, month=1, day=1)

    start_ts = int(start_dt.timestamp())
    bot_set = set(MY_TOP_ACCOUNTS_MINER.keys())

    if cat == "earn":
        # Считаем заработок: майнинг (mining_history) + звёзды по промокодам
        earned = {}
        unames = {}

        cur = await db.execute("""
            SELECT m.user_id, u.username, COALESCE(SUM(m.mined_stars), 0) as earned
            FROM mining_history m
            LEFT JOIN users u ON u.user_id = m.user_id
            WHERE m.start_ts >= ?
            GROUP BY m.user_id, u.username
        """, (start_ts,))
        for uid, uname, amt in await cur.fetchall():
            earned[uid] = earned.get(uid, 0) + (amt or 0)
            if uname:
                unames[uid] = uname

        # Звёзды за активацию промокодов типа stars
        if period == "all":
            promo_sql = """
                SELECT upc.user_id, u.username, COALESCE(SUM(pc.amount), 0)
                FROM used_promo_codes upc
                LEFT JOIN users u ON u.user_id = upc.user_id
                JOIN promo_codes pc ON pc.code = upc.code
                WHERE pc.type = 'stars'
                GROUP BY upc.user_id, u.username
            """
            promo_params = ()
        else:
            # Для today/week/month тоже фильтруем по времени
            promo_sql = """
                SELECT upc.user_id, u.username, COALESCE(SUM(pc.amount), 0)
                FROM used_promo_codes upc
                LEFT JOIN users u ON u.user_id = upc.user_id
                JOIN promo_codes pc ON pc.code = upc.code
                WHERE pc.type = 'stars' AND upc.used_at >= datetime(?, 'unixepoch')
                GROUP BY upc.user_id, u.username
            """
            promo_params = (start_ts,)

        cur = await db.execute(promo_sql, promo_params)
        for uid, uname, amt in await cur.fetchall():
            earned[uid] = earned.get(uid, 0) + (amt or 0)
            if uname:
                unames[uid] = uname

        rows = [
            (uid, unames.get(uid), val)
            for uid, val in earned.items()
            if val > 0
        ]
        rows.sort(key=lambda x: x[2], reverse=True)
        all_rows = rows
    elif cat == "mining":
        if period == "all":
            cur = await db.execute(
                "SELECT user_id, username, total_mining_seconds FROM users WHERE total_mining_seconds > 0 ORDER BY total_mining_seconds DESC"
            )
            rows = await cur.fetchall()
            all_rows = [(r[0], r[1], r[2]) for r in rows]
        else:
            # За период считаем секунды майнинга из mining_history (сбрасывается каждый день)
            cur = await db.execute("""
                SELECT m.user_id, u.username, COALESCE(SUM(m.mining_seconds), 0) AS val
                FROM mining_history m
                LEFT JOIN users u ON u.user_id = m.user_id
                WHERE m.start_ts >= ?
                GROUP BY m.user_id, u.username
                HAVING val > 0
                ORDER BY val DESC, m.user_id ASC
            """, (start_ts,))
            rows = await cur.fetchall()
            all_rows = [(r[0], r[1], r[2]) for r in rows]
    elif cat == "refs":
        # Для всех периодов считаем текущее количество рефералов, а не только новых
        # Реферал засчитывается только если запустил майнер хотя бы 1 раз
        if period == "all":
            time_filter = ""
            params = ()
        else:
            # registration_date хранится как TEXT (CURRENT_TIMESTAMP) — сравниваем через datetime
            time_filter = "AND datetime(r.registration_date) >= datetime(?, 'unixepoch')"
            params = (start_ts,)

        cur = await db.execute(f"""
            SELECT r.referrer_id AS uid, u.username, COUNT(*) AS val
            FROM users r
            LEFT JOIN users u ON u.user_id = r.referrer_id
            WHERE r.referrer_id IS NOT NULL AND r.miner_activations >= 1 {time_filter}
            GROUP BY r.referrer_id, u.username
            HAVING val > 0
            ORDER BY val DESC, r.referrer_id ASC
        """, params)
        rows = await cur.fetchall()
        all_rows = [(r[0], r[1], r[2]) for r in rows]
    elif cat == "tasks":
        # Подтверждённые подписки на спонсоров всех сервисов (sponsors.db), own не считается
        counts = await sponsor_task_counts(
            "miner", None if period == "all" else start_ts)
        cur = await db.execute("SELECT user_id, username FROM users")
        unames = {uid: uname for uid, uname in await cur.fetchall()}
        all_rows = sorted(
            ((uid, unames.get(uid), val) for uid, val in counts.items() if val > 0),
            key=lambda x: (-x[2], x[0]))
    else:
        return [], None

    # Отфильтровываем ботов из списка реальных пользователей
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
            first_name = chat.first_name or f"ID{uid}"
        except Exception:
            first_name = f"ID{uid}"

        name = f'<a href="tg://user?id={uid}"><b>{escape(first_name)}</b></a>'
        result.append((place_num, name, val, False))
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


def _format_top_value_miner(cat: str, val, ucur: str = "stars") -> str:
    if cat == "earn":
        if ucur == "usdt":
            return fmt_usd(val * USD_PER_STAR)
        return f"<code>{val:.4f}</code> {EMOJI['stars']}"
    elif cat == "mining":
        return f"<code>{format_duration(int(val))}</code> {EMOJI['time']}"
    elif cat == "refs":
        return f"{int(val)} реф."
    elif cat == "tasks":
        return f"{int(val)} зад."
    return str(val)


def _format_leaderboard_miner(cat: str, data: list, title: str, period: str, ucur: str = "stars") -> str:
    lines = [f"<b>{EMOJI['kubok']} Топ — {title}</b>"]

    periods_map = {"today": "Сегодня", "week": "Неделя", "month": "Месяц", "all": "Все время"}
    lines[-1] += f"\n<blockquote>{periods_map.get(period, period)}</blockquote>\n"

    place_emoji = {
        1: EMOJI["one"], 2: EMOJI["two"], 3: EMOJI["three"],
        4: EMOJI["four"], 5: EMOJI["five"], 6: EMOJI["six"],
        7: EMOJI["seven"], 8: EMOJI["eight"], 9: EMOJI["nine"],
        10: EMOJI["one"] + EMOJI["zero"]
    }

    for entry in data:
        place, name, val, is_bot = entry
        if place > 10:
            break

        line_value = _format_top_value_miner(cat, val, ucur)

        if cat == "mining":
            # Для майнинга не используем <code> чтобы не ломать эмодзи
            lines.append(
                f"<b>{place_emoji[place]} {name} — {line_value}</b>"
            )
        else:
            # Для остальных категорий используем <code>
            lines.append(
                f"<b>{place_emoji[place]} {name} — {line_value}</b>"
            )

    if not data:
        lines.append("<b>Нет игроков</b>")

    return "\n".join(lines)


MINER_TOP_CATEGORIES = [
    ("tasks", " ", "5258330865674494479"),
    ("refs", " ", "5258513401784573443"),
    ("mining", " ", "5258258882022612173"),
    ("earn", " ", "5258165702707125574"),
]

TIME_FILTERS = [
    ("today", "Сутки"),
    ("week", "Неделя"),
    ("month", "Месяц"),
    ("all", "Все время"),
]


def miner_top_keyboard(active_cat: str, active_period: str) -> InlineKeyboardMarkup:
    cat_row = []
    for cat, label, emoji_id in MINER_TOP_CATEGORIES:
        cat_row.append(
            InlineKeyboardButton(
                text=f"• {label}" if cat == active_cat else label,
                callback_data=f"mtop:{cat}:{active_period}",
                icon_custom_emoji_id=emoji_id,
            )
        )

    period_row = []
    for period, label in TIME_FILTERS:
        period_row.append(
            InlineKeyboardButton(
                text=f"• {label}" if period == active_period else label,
                callback_data=f"mtop:{active_cat}:{period}",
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
                    icon_custom_emoji_id="5258236805890710909"
                )
            ],
        ]
    )


# ===== ТОП ИГРОКОВ =====
@dp.callback_query(F.data == "top")
async def miner_top(callback: CallbackQuery):
    await _show_miner_top(callback, "tasks", "week")


@dp.callback_query(F.data.startswith("mtop:"))
async def miner_top_tab(callback: CallbackQuery):
    parts = callback.data.split(":")
    cat = parts[1]
    period = parts[2] if len(parts) > 2 else "week"
    await _show_miner_top(callback, cat, period)


async def _show_miner_top(callback: CallbackQuery, cat: str, period: str):
    titles = {"tasks": "Спонсоры", "refs": "Рефералы", "mining": "Майнинг", "earn": "Заработано"}
    title = titles.get(cat, cat)

    periods = {
        "today": "Сегодня",
        "week": "Неделя",
        "month": "Месяц",
        "all": "Все время",
    }

    ucur = await user_currency(callback.from_user.id) if callback.from_user else "stars"
    async with connect_db() as db:
        data, viewer_line = await _build_leaderboard_miner(
            db, cat, period,
            viewer_id=callback.from_user.id if callback.from_user else None
        )

    if not data:
        text = (
            f"<b>{EMOJI['kubok']} Топ — {title}\n"
            f"<blockquote>{periods.get(period, period)}</blockquote>\n\n"
            f"<b>Нет игроков</b>"
        )
    else:
        text = _format_leaderboard_miner(cat, data, title, period, ucur)
        if viewer_line:
            text += "\n\n" + viewer_line

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=miner_top_keyboard(cat, period),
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
        sponsor_counts = await sponsor_task_counts_all("miner", db)
        total_subs = sum(sponsor_counts.values())
        sponsor_counts_24h = await sponsor_task_counts("miner", day_ago)
        subs_today = sum(sponsor_counts_24h.values())

        # Намайнено звёзд - считаем из mining_history
        cur = await db.execute("SELECT COALESCE(SUM(mined_stars), 0) FROM mining_history")
        total_mined_val = (await cur.fetchone())[0]

        # За 24ч - считаем из mining_stats (дневные бакеты по МСК), т.к. mining_history
        # привязан к start_ts сессии и не учитывает майнинг активной сессии за сутки
        cur = await db.execute("SELECT COALESCE(SUM(mined), 0) FROM mining_stats WHERE day >= ?", (day_ago,))
        mined_today_val = (await cur.fetchone())[0]

        cur = await db.execute(
            "SELECT COALESCE(SUM(withdrawal),0) FROM users"
        )
        total_wd = (await cur.fetchone())[0]

        cur = await db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM withdrawal_log WHERE created_at >= ?",
            (day_ago,)
        )
        wd_today = (await cur.fetchone())[0]

    ucur = await user_currency(callback.from_user.id)
    text = (
        f"<b>{EMOJI['help']} Помощь / Статистика                  \n\n"
        f"{EMOJI['referals']} Всего пользователей: <code>{total_users}</code>\n"
        f"└ Новых за 24ч: <code>{new_24h}</code>\n\n"
        f"{EMOJI['tasks']} Подписки на спонсоров\n"
        f"├ Всего: <code>{total_subs}</code>\n"
        f"└ За 24ч: <code>{subs_today}</code>\n\n"
        f"{EMOJI['miner']} Намайнено {'USDT' if ucur == 'usdt' else 'звёзд'}\n"
        f"├ Всего: {fmt_money(total_mined_val, ucur)}\n"
        f"└ За 24ч: {fmt_money(mined_today_val, ucur)}\n\n"
        f"{EMOJI['meshok']} Выведено {'USDT' if ucur == 'usdt' else 'звёзд'}\n"
        f"├ Всего: {fmt_money_int(total_wd, ucur)}\n"
        f"└ За 24ч: {fmt_money_int(wd_today, ucur)}</b>"
    )

    async with connect_db() as db:
        cur = await db.execute("SELECT ref_notifications_enabled FROM users WHERE user_id = ?", (callback.from_user.id,))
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
                    text="Валюта",
                    callback_data="toggle_currency",
                    icon_custom_emoji_id=CUR_ICON.get(ucur, CUR_ICON["stars"])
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


@dp.callback_query(F.data == "toggle_currency")
async def toggle_currency(callback: CallbackQuery):
    user_id = callback.from_user.id
    ucur = await user_currency(user_id)
    new_cur = "usdt" if ucur == "stars" else "stars"
    async with connect_db() as db:
        await db.execute("UPDATE users SET currency = ? WHERE user_id = ?", (new_cur, user_id))
        await db.commit()
    label = "USDT" if new_cur == "usdt" else "Звёзды"
    await callback.answer(f"Валюта: {label}", show_alert=False)
    await hearts_help(callback)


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


# ===== ЕЖЕНЕДЕЛЬНЫЙ РОЗЫГРЫШ ТОПА (пятница, 00:00 МСК) =====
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


def _build_prize_caption_miner(sections: list) -> str:
    return (
            f"<b>{EMOJI['kubok']} Еженедельная раздача топу игроков!\n\n"
            + "\n\n".join(sections)
            + f"\n\n{EMOJI['podarok1']} Звезды уже зачислены на баланс победителей!\n\n"
              f"<blockquote>{EMOJI['cat']} Следующий розыгрыш в пятницу в 00:00 МСК!</blockquote></b>"
    )


async def _query_week_leaders_miner(db, cat: str, week_start_ts: int, bot_names: tuple) -> list:
    """Топ реальных игроков за неделю для категории (tasks/refs)."""
    bot_ph = ",".join("?" * len(bot_names))
    if cat == "tasks":
        # Подтверждённые подписки на спонсоров всех сервисов за неделю (sponsors.db)
        counts = await sponsor_task_counts("miner", week_start_ts)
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
    else:  # refs — активные рефералы, запустившие майнер за неделю (как в топе).
        # Реферал засчитывается только если реально запустил майнер хотя бы 1 раз.
        cur = await db.execute(
            f"SELECT rb.referrer_id AS uid, u.username, COUNT(DISTINCT rb.referee_id) AS val "
            f"FROM referral_bonuses rb "
            f"JOIN users ref ON ref.user_id = rb.referee_id AND ref.miner_activations >= 1 "
            f"LEFT JOIN users u ON u.user_id = rb.referrer_id "
            f"WHERE rb.bonus_type = 'time' AND rb.created_at >= ? "
            f"AND COALESCE(u.username,'') NOT IN ({bot_ph}) "
            f"GROUP BY rb.referrer_id, u.username HAVING val > 0 "
            f"ORDER BY val DESC, rb.referrer_id ASC LIMIT 2",
            (week_start_ts, *bot_names)
        )
    return await cur.fetchall()


async def run_weekly_top_prize_miner():
    """Disabled: Weekly top prizes moved to tasks bot. This function now does nothing."""
    # Временная заглушка: логика наград для топ-5 перенесена в tasks
    # В miner/hearts топ остаётся только для информации (через /top команду)
    while True:
        await asyncio.sleep(86400)  # Спит сутки, ничего не делая


@dp.message(Command("gettop"))
async def gettop_preview_miner(message: Message):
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
    bot_names = tuple(MY_TOP_ACCOUNTS_MINER.keys())

    sections = []
    for cat in ("tasks", "refs"):
        top_value = random.randint(20, 60)
        display_rows = []
        for i, buname in enumerate(bot_names[:3]):
            bval = max(1, int(top_value * bot_multipliers[i]))
            bname = MY_TOP_ACCOUNTS_MINER_NAMES.get(buname, buname)
            display_rows.append((
                i + 1,
                f'<a href="https://t.me/{buname}"><b>{escape(bname)}</b></a>',
                TOP_REWARDS_MINER[i + 1],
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
                TOP_REWARDS_MINER[place],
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
    caption = _build_prize_caption_miner(sections)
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
            f"{EMOJI['podarok1']} Начислено: +{TOP_REWARDS_MINER[4]} {EMOJI['stars']}</b>",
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
        f"<blockquote>{EMOJI['cat']} Хорошая работа!</blockquote></b>"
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
            "Использование:\n<code>/add URL [chat_id] [--limit N] [--title T] [--task_id ID] [--target N]</code>\n\n"
            "Примеры:\n"
            "<code>/add https://t.me/MyChannel</code> — канал (chat_id определится сам)\n"
            "<code>/add https://t.me/+инвайт -100123456789</code> — приватный канал\n"
            "<code>/add https://t.me/SomeBot?start=ref</code> — бот (проверка по /start)\n"
            "<code>/add https://t.me/SomeBot/app?startapp=xxx</code> — веб-апп (по доверию!)\n"
            "<code>/add https://t.me/MyChannel --limit 100</code> — заказ на 100 подписок "
            "(единый пул: создаётся один раз, раздают все боты; стата в /list_own)\n"
            "<code>/add https://t.me/MyChannel --task_id 1 --target 100</code> — канал с лимитом 100 подписок\n\n"
            "Управление: <code>/list_own</code> · <code>/off ID</code> · <code>/on ID</code> · <code>/del ID</code> "
            "(заказы — с O-префиксом: <code>/off O5</code>)",
            parse_mode="HTML"
        )
        return
    url = parts[1].strip()
    limit = 0
    title = "Кликни"
    task_id = 0
    target = 0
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
            if tok == "--task_id" and i + 1 < len(parts):
                task_id = int(parts[i + 1])
                i += 2
                continue
            if tok == "--target" and i + 1 < len(parts):
                target = int(parts[i + 1])
                i += 2
                continue
        except ValueError:
            await message.answer("Некорректное число в параметрах.", parse_mode="HTML")
            return
        pos.append(tok)
        i += 1
    if limit < 0 or target < 0:
        await message.answer("Параметры не могут быть отрицательными.",
                             parse_mode="HTML")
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
                # Проверка: бот должен быть в администраторах канала/группы
                try:
                    bot_member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
                    if bot_member.status not in ("administrator", "creator"):
                        await message.answer(f"❌ Бот не состоит в администраторах чата <code>{chat_id}</code>. Добавьте бота в админы и попробуйте снова.", parse_mode="HTML")
                        return
                except Exception as e:
                    await message.answer(f"❌ Не удалось проверить статус администратора: {e}", parse_mode="HTML")
                    return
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
    await own_core.add_sponsor(sponsor_type, title, url, chat_id, check_required,
                               message.from_user.id, task_id, target)
    await load_own_sponsors()

    text = (
        f"✅ OWN-спонсор добавлен:\n"
        f"Тип: <b>{sponsor_type}</b>\n"
        f"URL: {url}\n"
        f"chat_id: <code>{chat_id or '—'}</code>\n"
        f"Проверка: {'включена' if check_required else 'выключена (доверие)'}\n"
        f"Task ID: <code>{task_id}</code>\n"
        f"Target: <code>{target}</code>\n\n"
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
            check, target, price, status = o.get("check", 1), o["target"], o["price"], o["status"]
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
    await set_bot_commands(bot)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    asyncio.create_task(sponsor_penalty_loop())
    asyncio.create_task(own_orders_loop())
    asyncio.create_task(channel_queue_worker(bot))
    asyncio.create_task(bio_penalty_checker())
    asyncio.create_task(daily_activity_streak_reset())

    print("START")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
