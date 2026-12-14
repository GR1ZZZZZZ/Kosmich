import asyncio
try:
    import pysqlite3 as _sqlite3
    import sys as _sys
    _sys.modules["sqlite3"] = _sqlite3
except ImportError:
    pass
import aiosqlite
import calendar
import io
import os
import random
import re
import time
import logging
import traceback
from pathlib import Path
from html import escape

import aiogram
import inspect



def _load_env_fallback(env_path: Path):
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


_here = Path(__file__).resolve().parent
_ENV_CANDIDATES = [_here / ".env", _here.parent / ".env", _here.parent.parent / ".env", Path(".env")]
_ENV_PATH = next((p for p in _ENV_CANDIDATES if p.exists()), _ENV_CANDIDATES[0])
try:
    from dotenv import load_dotenv
    load_dotenv(_ENV_PATH)
except ImportError:
    _load_env_fallback(_ENV_PATH)

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    InputRichMessage, InputRichMessageMedia, InputMediaPhoto, BufferedInputFile,
    BotCommand,
)
from aiogram.client.session.aiohttp import AiohttpSession
from aiohttp_socks import ProxyConnector
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from sponsors_core import SponsorIntegration, pricing
from sponsors_core.adapters import get_adapter, linkni as _linkni


class LazyProxyAiohttpSession(AiohttpSession):
    """AiohttpSession that creates ProxyConnector lazily on first use."""

    def __init__(self, proxy_url: str):
        self._proxy_url = proxy_url
        self._connector = None
        super().__init__(proxy=None)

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
        connector = self._create_connector()
        if self._should_reset_connector:
            await self.close()
        if self._session is None or self._session.closed:
            from aiohttp import ClientSession
            from aiogram.client.session.aiohttp import USER_AGENT, SERVER_SOFTWARE
            from aiogram import __version__
            self._session = ClientSession(
                connector=connector,
                headers={USER_AGENT: f"{SERVER_SOFTWARE} aiogram/{__version__}"},
            )
            self._should_reset_connector = False
        return self._session


TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN_TASKS", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "HETHETHETHETHETHETHETHETHET")
PROXY_URL = os.getenv("PROXY_URL", "")
WEBHOOK_BASE_URL = os.getenv("WEBHOOK_BASE_URL", "")
MINIAPP_URL = os.getenv("TASKS_MINIAPP_URL", "")
CHANNEL_URL = os.getenv("TASKS_CHANNEL_URL") or os.getenv("CHANNEL_LIVE", "")
REF_CARD_FID = os.getenv("TASKS_REF_CARD_FID", "")
REF_CARD_FID_STARS = os.getenv("TASKS_REF_CARD_FID_STARS", "")
PIGGY_FID = {"stars": os.getenv("TASKS_PIGGY_FID_STARS", ""),
             "usdt": os.getenv("TASKS_PIGGY_FID_USDT", "")}
WD_PAYOUT_FID = {
    "stars": os.getenv("TASKS_WD_PAYOUT_FID_STARS", ""),
    "cryptobot": os.getenv("TASKS_WD_PAYOUT_FID_CRYPTOBOT", ""),
    "xrocket": os.getenv("TASKS_WD_PAYOUT_FID_XROCKET", ""),
    "gifts": os.getenv("TASKS_WD_PAYOUT_FID_GIFTS", ""),
    "default": os.getenv("TASKS_WD_PAYOUT_FID_DEFAULT", ""),
}
WD_SCREEN_FID = {
    "stars": os.getenv("TASKS_WD_SCREEN_FID_STARS", ""),
    "usdt": os.getenv("TASKS_WD_SCREEN_FID_USDT", ""),
}
TOP_FID = {
    ("refs", "usdt"): os.getenv("TASKS_TOP_FID_REFS_USDT", ""),
    ("refs", "stars"): os.getenv("TASKS_TOP_FID_REFS_STARS", ""),
    ("tasks", "usdt"): os.getenv("TASKS_TOP_FID_TASKS_USDT", ""),
    ("tasks", "stars"): os.getenv("TASKS_TOP_FID_TASKS_STARS", ""),
}
_TOP_REF = (1616, 973)
_TOP_TPL = {}
CHANNEL_ID_TASKS = os.getenv("CHANNEL_ID_TASKS", "") or "-1005976848668"  # FLOWLYcash (выплаты)
NEWS_CHANNEL_ID = os.getenv("NEWS_CHANNEL_ID", "") or "-1006019844523"  # FLOWLYnews (новости)

USD_PER_STAR = 0.015
MIN_CHECK_USD = 0.05
SUB_PAYOUT_USD = 0.006
REWARD_PER_CHANNEL_USD = 0.007
SUBS_TO_CHECK = int(MIN_CHECK_USD / SUB_PAYOUT_USD)

REF_PCTS = {1: 0.10, 2: 0.03, 3: 0.01}
HOLD_HOURS = {"mgram": 72.0, "trafsly": 12.0}
HOLD_DEFAULT_H = float(os.getenv("TASKS_HOLD_HOURS", "24"))
SP_DB = Path(__file__).parent / "data" / "sponsors.db"

sponsor_integration = SponsorIntegration(
    bot_name="tasks",
    webhook_base_url=WEBHOOK_BASE_URL,
    piarflow_bot_id=int(os.getenv("PIARFLOW_BOT_ID_TASKS", "0") or 0),
    proxy=PROXY_URL,
)

# ---------- piggy bank (копилочка) ----------
def _piggy_title(y: int, m: int) -> str:
    if m == 12:
        s = "Новогодней"
    elif m <= 2:
        s = "Зимней"
    elif m <= 5:
        s = "Весенней"
    elif m <= 8:
        s = "Летней"
    else:
        s = "Осенней"
    return f"{s} копилочки"


_PIGGY_NOM = {
    "Новогодней копилочки": "Новогодняя копилочка",
    "Зимней копилочки": "Зимняя копилочка",
    "Весенней копилочки": "Весенняя копилочка",
    "Летней копилочки": "Летняя копилочка",
    "Осенней копилочки": "Осенняя копилочка",
}


def _piggy_nominative(title: str) -> str:
    return _PIGGY_NOM.get(title, title)


def _piggy_share(m: int) -> float:
    """Доля от 40% юзера, идущая в копилку. Новогодняя (декабрь) — 20%, остальные — 10%."""
    return 0.20 if m == 12 else 0.10


PIGGY_PRIZES = [(1, 0.50), (2, 0.20), (3, 0.15), (4, 0.10), (5, 0.05)]
_PIGGY_COLS = "id,key,title,month,start_ts,end_ts,pool_usd,status,created_at,finished_at,results_fid"

# Экономика tasks: юзер получает 40% от цены спонсора
TASKS_USER_SHARE = 0.40
_MONTHS_RU = ["январь", "февраль", "март", "апрель", "май", "июнь",
              "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"]

MIN_WD_STARS = 50
MAX_WD_STARS = 10000
MIN_WD_USD = 0.75
MAX_WD_USD = 150.0
WD_PANEL_MAX_X = 980

CUR_ICON = {"stars": "5463289097336405244", "usdt": "5406841020769936275"}
E_STAR = '<tg-emoji emoji-id="5463289097336405244">⭐</tg-emoji>'
E_USDT = '<tg-emoji emoji-id="5406841020769936275">💎</tg-emoji>'

EMOJI = {
    "profile": '<tg-emoji emoji-id="5348085180965888383">📊</tg-emoji>',
    "chart": '<tg-emoji emoji-id="5348583388582292332">📊</tg-emoji>',
    "megaphone": '<tg-emoji emoji-id="5348262829403188108">📢</tg-emoji>',
    "link": '<tg-emoji emoji-id="5345929468160549173">🔗</tg-emoji>',
    "clock": '<tg-emoji emoji-id="5348238653032276953">⏰</tg-emoji>',
    "check": '<tg-emoji emoji-id="5348445670455943636">✅</tg-emoji>',
    "rocket": '<tg-emoji emoji-id="5348035114532122116">🚀</tg-emoji>',
    "briefcase": '<tg-emoji emoji-id="5345941322270289475">💼</tg-emoji>',
    "gem": '<tg-emoji emoji-id="5346173765900345546">💎</tg-emoji>',
    "heart": '<tg-emoji emoji-id="5345827101910016551">❤️</tg-emoji>',
    "phone": '<tg-emoji emoji-id="5348302330217407740">📱</tg-emoji>',
    "user": '<tg-emoji emoji-id="5348085180965888383">👤</tg-emoji>',
    "doc": '<tg-emoji emoji-id="5348473175426508545">📄</tg-emoji>',
    "pointer": '<tg-emoji emoji-id="5346248111784240187">👆</tg-emoji>',
    "globe": '<tg-emoji emoji-id="5346326241534323458">🌐</tg-emoji>',
    "bulb": '<tg-emoji emoji-id="5348215460208878827">💡</tg-emoji>',
    "chat": '<tg-emoji emoji-id="5348438721198860908">💬</tg-emoji>',
    "card": '<tg-emoji emoji-id="5348533712990547627">💳</tg-emoji>',
    "wallet": '<tg-emoji emoji-id="5346214507960120304">👛</tg-emoji>',
    "flag": '<tg-emoji emoji-id="5346094278940602435">🚩</tg-emoji>',
    "gear": '<tg-emoji emoji-id="5346034969737208590">⚙️</tg-emoji>',
    "warn": '<tg-emoji emoji-id="5348518573230833874">⚠️</tg-emoji>',
    "pencil": '<tg-emoji emoji-id="5346098011267184149">✏️</tg-emoji>',
    "bookmark": '<tg-emoji emoji-id="5348117638033744387">🔖</tg-emoji>',
    "robot": '<tg-emoji emoji-id="5348419419615834928">🤖</tg-emoji>',
    "tasks": '<tg-emoji emoji-id="5346207434148980520">📋</tg-emoji>',
    "shield": '<tg-emoji emoji-id="5348568648254529148">🛡</tg-emoji>',
    "refresh": '<tg-emoji emoji-id="5348235921433080508">🔄</tg-emoji>',
    "note": '<tg-emoji emoji-id="5348573222394703417">📝</tg-emoji>',
    "game": '<tg-emoji emoji-id="5346330892983902055">🎮</tg-emoji>',
    "star": '<tg-emoji emoji-id="5348221138155644425">⭐</tg-emoji>',
    "key": '<tg-emoji emoji-id="5348414987209582762">🔑</tg-emoji>',
    "play": '<tg-emoji emoji-id="5346061018713867226">▶️</tg-emoji>',
    "chat2": '<tg-emoji emoji-id="5346315727454380946">💬</tg-emoji>',
    "pc": '<tg-emoji emoji-id="5348148119416647123">💻</tg-emoji>',
    "gift": '<tg-emoji emoji-id="5345916304085790027">🎁</tg-emoji>',
    "cross": '<tg-emoji emoji-id="5346162259682960806">❌</tg-emoji>',
    "plus": '<tg-emoji emoji-id="5348275546801352924">➕</tg-emoji>',
    "money": '<tg-emoji emoji-id="5348042428861427522">💰</tg-emoji>',
    "sparkles": '<tg-emoji emoji-id="5346144452748553633">✨</tg-emoji>',
    "growth": '<tg-emoji emoji-id="5348080258933369368">📈</tg-emoji>',
    "question": '<tg-emoji emoji-id="5348109529135490689">❓</tg-emoji>',
    "group": '<tg-emoji emoji-id="5345899231590789685">👥</tg-emoji>',
    "folder": '<tg-emoji emoji-id="5346047231868842344">🗂</tg-emoji>',
    "ext": '<tg-emoji emoji-id="5348411100264180956">↗️</tg-emoji>',
    "lock": '<tg-emoji emoji-id="5348238811946067276">🔐</tg-emoji>',
    "grad": '<tg-emoji emoji-id="5348078193054101862">🎓</tg-emoji>',
    "piggy": '<tg-emoji emoji-id="5345916304085790027">🎁</tg-emoji>',
    "pb_start": '<tg-emoji emoji-id="6190715854150177312">🔹</tg-emoji>',
    "pb_mid_empty": '<tg-emoji emoji-id="5204187734847030429">⬜</tg-emoji>',
    "pb_mid_half": '<tg-emoji emoji-id="6197389447349145286">🌓</tg-emoji>',
    "pb_mid_full": '<tg-emoji emoji-id="6188183270849516093">🟩</tg-emoji>',
    "pb_end_empty": '<tg-emoji emoji-id="5204094160394554517">⚪</tg-emoji>',
    "pb_end_half": '<tg-emoji emoji-id="6192457922950205514">🌓</tg-emoji>',
    "pb_end_full": '<tg-emoji emoji-id="6190211745248710668">🏆</tg-emoji>',
    "padlock": '<tg-emoji emoji-id="5346248992252540255">🔒</tg-emoji>',
    "fire": '<tg-emoji emoji-id="5348195845093238808">🔥</tg-emoji>',
    "search": '<tg-emoji emoji-id="5348055635885861226">🔍</tg-emoji>',
    "headphones": '<tg-emoji emoji-id="5348564293157695085">🎧</tg-emoji>',
    "infinity": '<tg-emoji emoji-id="5348358693073237926">♾</tg-emoji>',
    "left": '<tg-emoji emoji-id="5346005218498749366">⬅️</tg-emoji>',
    "right": '<tg-emoji emoji-id="5346231249742639365">➡️</tg-emoji>',
    "pause": '<tg-emoji emoji-id="5346302151062760466">⏸</tg-emoji>',
    "trash": '<tg-emoji emoji-id="5346247909920782449">🗑</tg-emoji>',
    "eyes": '<tg-emoji emoji-id="5348262485805803670">👀</tg-emoji>',
    "outbox": '<tg-emoji emoji-id="5346148142125461987">📤</tg-emoji>',
    "trophy": '<tg-emoji emoji-id="5348375383316146088">🏆</tg-emoji>',
    "mute": '<tg-emoji emoji-id="5346172155287610450">🔕</tg-emoji>',
    "bird": '<tg-emoji emoji-id="5366432181742775665">🐦</tg-emoji>',
    "satellite": '<tg-emoji emoji-id="5363949944048756047">📡</tg-emoji>',
    "whitecircle": '<tg-emoji emoji-id="5363992653203549636">⚪</tg-emoji>',
    "camera": '<tg-emoji emoji-id="5366220195041948151">📷</tg-emoji>',
    "ban": '<tg-emoji emoji-id="5348568648254529148">🛡</tg-emoji>',
    "clipboard": '<tg-emoji emoji-id="5348473175426508545">📄</tg-emoji>',
    "info": '<tg-emoji emoji-id="5348109529135490689">❓</tg-emoji>',
    "tab_sponsors": '<tg-emoji emoji-id="5346047231868842344">🗂</tg-emoji>',
}

if not TELEGRAM_BOT_TOKEN:
    raise SystemExit("TELEGRAM_BOT_TOKEN_TASKS is not set in .env")

if PROXY_URL and PROXY_URL.startswith("socks5://"):
    session = LazyProxyAiohttpSession(PROXY_URL)
elif PROXY_URL:
    session = AiohttpSession(proxy=PROXY_URL)
else:
    session = AiohttpSession()

bot = Bot(token=TELEGRAM_BOT_TOKEN, session=session)
dp = Dispatcher()

# --- Activity tracking + ban (middleware) ---
_seen_cache: dict[int, float] = {}
_ban_cache: dict[int, tuple[bool, float]] = {}


async def _touch_last_seen(user_id: int) -> None:
    now = time.time()
    if now - _seen_cache.get(user_id, 0) < 60:
        return
    _seen_cache[user_id] = now
    try:
        async with connect_db() as db:
            await db.execute("UPDATE users SET last_seen=? WHERE user_id=?",
                             (int(now), user_id))
            await db.commit()
    except Exception:
        pass


async def _is_banned(user_id: int) -> bool:
    now = time.time()
    hit = _ban_cache.get(user_id)
    if hit and now - hit[1] < 300:
        return hit[0]
    banned = False
    try:
        async with connect_db() as db:
            cur = await db.execute("SELECT is_banned FROM users WHERE user_id=?", (user_id,))
            row = await cur.fetchone()
            banned = bool(row and row[0])
    except Exception:
        pass
    _ban_cache[user_id] = (banned, now)
    return banned


class _GuardMiddleware:
    """Бан блокирует все апдейты; активность пишется в users.last_seen (троттлинг 60с)."""

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user:
            if await _is_banned(user.id):
                try:
                    if hasattr(event, "answer"):
                        kw = {"show_alert": True} if hasattr(event, "message") else {}
                        await event.answer("Вы заблокированы.", **kw)
                except Exception:
                    pass
                return
            await _touch_last_seen(user.id)
        return await handler(event, data)


try:
    from aiogram import BaseMiddleware

    class _Mw(BaseMiddleware):
        async def __call__(self, handler, event, data):
            return await _GuardMiddleware()(handler, event, data)

    _guard = _Mw()
    dp.message.middleware(_guard)
    dp.callback_query.middleware(_guard)
except Exception:
    pass

# Database paths - configurable via env for deployment (Amvera, etc.)
DB_PATH = Path(os.getenv("DB_PATH_TASKS", "data/tasks_users.db"))
ASSETS_DIR = Path(__file__).parent / "assets"
SP_DB = Path(os.getenv("SPONSORS_DB_PATH", "data/sponsors.db"))


def _tick(label: str, t0: float) -> float:
    """Лог времени шага обработки (мс), возвращает новый t0."""
    logging.info("[perf] %s: %.0f ms", label, (time.time() - t0) * 1000)
    return time.time()


def connect_db():
    return aiosqlite.connect(DB_PATH, timeout=60)


async def _ref_graph():
    """Referral graph for currency users: parent map, created_at, children adjacency."""
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT user_id, referrer_id, created_at FROM users WHERE currency IS NOT NULL")
        rows = await cur.fetchall()
    parent, created, children = {}, {}, {}
    for uid, rid, cat in rows:
        parent[uid] = rid
        created[uid] = cat or 0
        if rid:
            children.setdefault(rid, []).append(uid)
    return parent, created, children


def _descendants(children: dict, uid: int, max_depth: int = 3):
    """BFS descendants of uid up to max_depth -> list of (depth, rid)."""
    out, seen, frontier = [], {uid}, [uid]
    for d in range(1, max_depth + 1):
        nxt = []
        for p in frontier:
            for c in children.get(p, ()):
                if c not in seen:
                    seen.add(c)
                    nxt.append(c)
                    out.append((d, c))
        frontier = nxt
    return out


def _ref_counts(parent: dict, created: dict, cutoff=None):
    """Per-root descendant counts (depth<=3) — replaces WITH RECURSIVE tree queries."""
    counts = {}
    for uid, cat in created.items():
        if cutoff and cat < cutoff:
            continue
        p, d, seen = parent.get(uid), 0, {uid}
        while p in parent and d < 3 and p not in seen:
            seen.add(p)
            d += 1
            counts[p] = counts.get(p, 0) + 1
            p = parent.get(p)
    return counts


async def _ref_children_all():
    """Children adjacency for ALL users (no currency filter)."""
    async with connect_db() as db:
        cur = await db.execute("SELECT user_id, referrer_id FROM users")
        rows = await cur.fetchall()
    children = {}
    for uid, rid in rows:
        if rid:
            children.setdefault(rid, []).append(uid)
    return children


async def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with connect_db() as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            currency TEXT,
            balance REAL DEFAULT 0,
            referrer_id INTEGER,
            referrals INTEGER DEFAULT 0,
            main_msg_id INTEGER DEFAULT 0,
            ref_notifications_enabled INTEGER DEFAULT 1,
            ref_balance REAL DEFAULT 0,
            ref_held REAL DEFAULT 0,
            held_balance REAL DEFAULT 0,
            created_at INTEGER DEFAULT 0
        )
        """)
        cur = await db.execute("PRAGMA table_info(users)")
        cols = {r[1] for r in await cur.fetchall()}
        if "main_msg_id" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN main_msg_id INTEGER DEFAULT 0")
        if "ref_notifications_enabled" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN ref_notifications_enabled INTEGER DEFAULT 1")
        if "ref_balance" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN ref_balance REAL DEFAULT 0")
        if "ref_held" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN ref_held REAL DEFAULT 0")
        if "held_balance" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN held_balance REAL DEFAULT 0")
        if "ref_code" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN ref_code TEXT")
        if "last_seen" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN last_seen INTEGER DEFAULT 0")
        if "is_banned" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0")
        
        await db.execute("""
        CREATE TABLE IF NOT EXISTS credits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount_usd REAL NOT NULL,
            kind TEXT NOT NULL DEFAULT 'task',
            level INTEGER DEFAULT 0,
            url TEXT DEFAULT '',
            from_user_id INTEGER,
            status TEXT NOT NULL DEFAULT 'released',
            release_at INTEGER,
            created_at INTEGER DEFAULT 0
        )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_credits_user ON credits(user_id, url, status)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_credits_rel ON credits(status, release_at)")
        await db.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount_usd REAL,
            currency TEXT,
            method TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            created_at INTEGER DEFAULT 0
        )
        """)
        cur = await db.execute("PRAGMA table_info(withdrawals)")
        wcols = {r[1] for r in await cur.fetchall()}
        if "method" not in wcols:
            await db.execute("ALTER TABLE withdrawals ADD COLUMN method TEXT DEFAULT ''")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS piggy_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE,
            title TEXT,
            month TEXT,
            start_ts INTEGER,
            end_ts INTEGER,
            pool_usd REAL DEFAULT 0,
            status TEXT DEFAULT 'active',
            created_at INTEGER DEFAULT 0,
            finished_at INTEGER DEFAULT 0,
            results_fid TEXT DEFAULT ''
        )
        """)
        await db.execute("""
        CREATE TABLE IF NOT EXISTS piggy_contrib (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER,
            user_id INTEGER,
            url TEXT,
            amount_usd REAL,
            clawed INTEGER DEFAULT 0,
            created_at INTEGER DEFAULT 0,
            UNIQUE(event_id, user_id, url)
        )
        """)
        cur = await db.execute(
            "SELECT sql FROM sqlite_master WHERE name='piggy_contrib'")
        ddl = (await cur.fetchone() or [""])[0] or ""
        if "UNIQUE(event_id, url)" in ddl:
            await db.execute("ALTER TABLE piggy_contrib RENAME TO piggy_contrib_old")
            await db.execute("""
            CREATE TABLE piggy_contrib (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER,
                user_id INTEGER,
                url TEXT,
                amount_usd REAL,
                clawed INTEGER DEFAULT 0,
                created_at INTEGER DEFAULT 0,
                UNIQUE(event_id, user_id, url)
            )
            """)
            await db.execute(
                "INSERT OR IGNORE INTO piggy_contrib"
                "(event_id,user_id,url,amount_usd,clawed,created_at) "
                "SELECT event_id,user_id,url,amount_usd,clawed,created_at "
                "FROM piggy_contrib_old")
            await db.execute("DROP TABLE piggy_contrib_old")
        pcols = {r[1] for r in await (await db.execute("PRAGMA table_info(piggy_contrib)")).fetchall()}
        if "kind" not in pcols:
            await db.execute("ALTER TABLE piggy_contrib ADD COLUMN kind TEXT DEFAULT ''")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS piggy_winners (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER,
            place INTEGER,
            user_id INTEGER,
            tickets INTEGER,
            amount_usd REAL,
            created_at INTEGER DEFAULT 0
        )
        """)
        await db.commit()


async def _del_main(chat_id: int, uid: int):
    async with connect_db() as db:
        cur = await db.execute("SELECT main_msg_id FROM users WHERE user_id=?", (uid,))
        row = await cur.fetchone()
    mid = row[0] if row else 0
    if mid:
        try:
            await bot.delete_message(chat_id, mid)
        except Exception:
            pass


async def _set_main(uid: int, mid: int):
    async with connect_db() as db:
        await db.execute("UPDATE users SET main_msg_id=? WHERE user_id=?", (mid, uid))
        await db.commit()


async def get_user(user_id: int):
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT user_id, username, full_name, currency, balance, held_balance, "
            "ref_balance, ref_held, referrer_id, ref_code FROM users WHERE user_id = ?",
            (user_id,))
        row = await cur.fetchone()
    if not row:
        return None
    return {
        "user_id": row[0], "username": row[1], "full_name": row[2],
        "currency": row[3], "balance": row[4] or 0.0, "held_balance": row[5] or 0.0,
        "ref_balance": row[6] or 0.0, "ref_held": row[7] or 0.0,
        "referrer_id": row[8], "ref_code": row[9],
    }


async def _ref_code(user: dict) -> str:
    code = user.get("ref_code")
    if code:
        return code
    uid = user["user_id"]
    async with connect_db() as db:
        for _ in range(10):
            code = "".join(random.choices(
                "abcdefghjkmnpqrstuvwxyz23456789", k=8))
            cur = await db.execute(
                "SELECT 1 FROM users WHERE ref_code=?", (code,))
            if not await cur.fetchone():
                await db.execute(
                    "UPDATE users SET ref_code=? WHERE user_id=?", (code, uid))
                await db.commit()
                return code
    return ""


def _avail(user: dict) -> float:
    return (user.get("balance") or 0.0) + (user.get("ref_balance") or 0.0)


def _held(user: dict) -> float:
    return (user.get("held_balance") or 0.0) + (user.get("ref_held") or 0.0)


_PAID_CACHE = (0.0, 0.0)


async def paid_total_usd() -> float:
    global _PAID_CACHE
    if time.time() - _PAID_CACHE[1] < 30:
        return _PAID_CACHE[0]
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT COALESCE(SUM(amount_usd), 0) FROM withdrawals WHERE status = 'paid'")
        v = (await cur.fetchone())[0] or 0.0
    _PAID_CACHE = (v, time.time())
    return v


async def user_paid_usd(user_id: int) -> float:
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT COALESCE(SUM(amount_usd), 0) FROM withdrawals "
            "WHERE user_id = ? AND status = 'paid'", (user_id,))
        return (await cur.fetchone())[0] or 0.0


def fmt_money(usd: float, cur: str) -> str:
    if cur == "stars":
        return f"{usd / USD_PER_STAR:.0f} ⭐"
    return f"{usd:.2f}$"


def fmt_text(usd: float, cur: str) -> str:
    if cur == "stars":
        return f"{usd / USD_PER_STAR:.2f} {E_STAR}"
    return f"{usd:.2f} {E_USDT}"


def fmt_rich(usd: float, cur: str) -> str:
    e = E_STAR if cur == "stars" else E_USDT
    if cur == "stars":
        return f"{usd / USD_PER_STAR:.4f} {e}"
    return f"{usd:.4f} {e}"


def fmt_min_check(cur: str) -> str:
    if cur == "stars":
        return f"{MIN_CHECK_USD / USD_PER_STAR:.2f} ⭐"
    return f"{MIN_CHECK_USD:.2f}$"


_CHECK_USD_STEP = 0.05


def _check_usd(balance_usd: float) -> float:
    """Следующий чек-порог (каждые 0.05$)."""
    step = _CHECK_USD_STEP
    return (int(balance_usd / step + 1e-6) + 1) * step


def _check_stars(bal_stars: float):
    """(подпись, порог): до подарка 15/25⭐, до вывода 50⭐ и шаги +5."""
    if bal_stars < 15.0 - 1e-9:
        return "подарка", 15.0
    if bal_stars < 25.0 - 1e-9:
        return "подарка", 25.0
    if bal_stars < 50.0 - 1e-9:
        return "вывода", 50.0
    return "вывода", (50.0 + 5.0 * (int((bal_stars - 50.0) / 5 + 1e-6) + 1))


def fmt_compact(usd: float, cur: str) -> str:
    v = usd / USD_PER_STAR if cur == "stars" else usd
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return f"{s} ⭐" if cur == "stars" else f"{s}$"


def fmt_compact_rich(usd: float, cur: str) -> str:
    s = fmt_compact(usd, cur)
    return s[:-1] + " " + E_STAR if cur == "stars" and s.endswith("⭐") else s


def _trim2(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def fmt_per_channel(cur: str) -> str:
    if cur == "stars":
        return f"{REWARD_PER_CHANNEL_USD / USD_PER_STAR:.2f} ⭐"
    return fmt_compact(REWARD_PER_CHANNEL_USD, cur)


def card_amount(usd: float, cur: str) -> str:
    if cur == "stars":
        return f"{usd / USD_PER_STAR:.2f} ⭐"
    return f"{usd:.2f}$"


_PROFILE_TPL = {"usdt": ASSETS_DIR / "profile_usdt.jpg",
                "stars": ASSETS_DIR / "profile_stars.jpg"}
_PROFILE_REF = (1280, 674)
_PROFILE_POS = {
    "avatar": (75, 65, 104),
    "label": (96, 250),
    "balance": (96, 354),
    "subs": (202, 558),
    "earned": (588, 558),
    "refs": (1009, 558),
}
_PROFILE_ACCENT = {"usdt": (52, 211, 153, 255), "stars": (255, 181, 46, 255)}
_PROFILE_BAL_COLOR = {"usdt": (53, 230, 170, 255), "stars": (255, 181, 46, 255)}
_PROFILE_BAL_DEEP = {"usdt": (30, 180, 130, 255), "stars": (255, 153, 0, 255)}
_PROFILE_BAL_LIGHT = {"usdt": (140, 245, 210, 255), "stars": (255, 229, 160, 255)}


def _fit_font(draw, txt, size, max_w, bold=True):
    font = _font(size, bold)
    while size > 12 and draw.textlength(txt, font=font) > max_w:
        size -= 1
        font = _font(size, bold)
    return font


def generate_user_card(ucur: str, avatar_raw, full_name: str, username: str,
                       balance_usd: float, subscriptions: int,
                       earned_usd: float, referrals: int) -> bytes | None:
    tpl = _PROFILE_TPL.get(ucur)
    if not tpl.exists():
        return None
    img = Image.open(tpl).convert("RGBA")
    rw, rh = _PROFILE_REF
    sx, sy = img.width / rw, img.height / rh
    draw = ImageDraw.Draw(img, "RGBA")
    accent = _PROFILE_ACCENT.get(ucur, (200, 200, 200, 255))

    ax, ay, av = _PROFILE_POS["avatar"]
    av_size = int(av * min(sx, sy))
    if ucur == "stars":
        rings = [(2, 2, (255, 211, 106, 170)), (5, 3, (255, 229, 160, 255))]
        glow_rgb = (255, 153, 0, 70)
    else:
        rings = [(2, 2, (*accent[:3], 150)), (5, 3, (*accent[:3], 255))]
        glow_rgb = (*accent[:3], 55)
    draw_user_header(
        img, avatar_raw, _clean_name(full_name), username,
        int(ax * sx), int(ay * sy), av_size,
        gap=int(14 * sx), name_size=int(30 * min(sx, sy)),
        user_size=int(21 * min(sy, sy)), accent=accent, rings=rings,
        glow_rgb=glow_rgb, name_color=(255, 255, 255, 255),
        sub_color=(195, 205, 220, 255), max_text_w=int(660 * sx))

    lx, ly = _PROFILE_POS["label"]
    f_lab = _font(int(26 * min(sx, sy)))
    draw.text((int(lx * sx), int(ly * sy)), "БАЛАНС", font=f_lab,
              fill=(190, 200, 215, 255), anchor="ls")

    bx, by = _PROFILE_POS["balance"]
    bal_v = balance_usd / USD_PER_STAR if ucur == "stars" else balance_usd
    if ucur == "stars":
        bal_v = _floor_stars(bal_v)
    else:
        bal_v = _floor_usd(bal_v)
    unit = "$" if ucur == "usdt" else ""
    bal_txt = f"{bal_v:.2f} {unit}".rstrip()
    f_bal = _fit_font(draw, bal_txt, int(72 * min(sy, sy)), int(600 * sx))
    col = _PROFILE_BAL_COLOR.get(ucur, accent)
    bx2, by2 = int(bx * sx), int(by * sy)
    gl = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(gl).text((bx2, by2), bal_txt, font=f_bal,
                            fill=(*col[:3], 80), anchor="ls")
    img.alpha_composite(gl.filter(ImageFilter.GaussianBlur(9)))
    if ucur == "stars":
        deep = _PROFILE_BAL_DEEP["stars"]
        light = _PROFILE_BAL_LIGHT["stars"]
        draw.text((bx2, by2 + int(2 * sy)), bal_txt, font=f_bal, fill=deep, anchor="ls")
        draw.text((bx2, by2), bal_txt, font=f_bal, fill=col, anchor="ls")
        draw.text((bx2, by2 - int(1 * sy)), bal_txt, font=f_bal,
                  fill=(*light[:3], 130), anchor="ls")
        bb = draw.textbbox((bx2, by2), bal_txt, font=f_bal, anchor="ls")
        ic = _stars_icon()
        if ic is not None:
            isz = int(56 * min(sx, sy))
            _paste_icon(img, ic, bb[2] + int(12 * sx),
                        (bb[1] + bb[3]) // 2 - isz // 2, isz)
    else:
        draw.text((bx2, by2), bal_txt, font=f_bal, fill=col, anchor="ls")

    earned_v = earned_usd / USD_PER_STAR if ucur == "stars" else earned_usd
    if ucur == "stars":
        earned_v = _floor_stars(earned_v)
    else:
        earned_v = _floor_usd(earned_v)
    stats = [
        ("subs", str(int(subscriptions))),
        ("earned", f"{earned_v:.2f}"),
        ("refs", str(int(referrals))),
    ]
    for key, txt in stats:
        sx0, sy0 = _PROFILE_POS[key]
        mw = int(330 * sx)
        f_st = _fit_font(draw, txt, int(36 * min(sy, sy)), mw)
        px0, py0 = int(sx0 * sx), int(sy0 * sy)
        if key == "earned":
            px0 += int(draw.textlength(" ", font=f_st))
        draw.text((px0, py0), _truncate(txt, f_st, mw, draw), font=f_st,
                  fill=(240, 244, 252, 255), anchor="ls")
        if key == "earned":
            bb = draw.textbbox((px0, py0), txt, font=f_st, anchor="ls")
            if ucur == "stars":
                ic = _stars_icon()
                if ic is not None:
                    isz = int(36 * min(sx, sy))
                    _paste_icon(img, ic, bb[2] + int(8 * sx),
                                (bb[1] + bb[3]) // 2 - isz // 2, isz)
            else:
                draw.text((bb[2] + int(6 * sx), py0), "$", font=f_st,
                          fill=(240, 244, 252, 255), anchor="ls")

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=85)
    return buf.getvalue()


_font_cache = {}

def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key in _font_cache:
        return _font_cache[key]
    names = [
        "arialbd.ttf" if bold else "arial.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "NotoSans-Bold.ttf" if bold else "NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    ]
    for n in names:
        try:
            f = ImageFont.truetype(n, size)
            _font_cache[key] = f
            return f
        except Exception:
            continue
    f = ImageFont.load_default()
    _font_cache[key] = f
    return f


def _truncate(text: str, font, max_w: int, draw) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


async def render_help_card(
    total_users: int,
    new_24h: int,
    total_tasks: int,
    tasks_24h: int,
    total_earned_usd: float,
    earned_24h_usd: float,
    total_withdrawn_usd: float,
    withdrawn_24h_usd: float,
    ucur: str = "usdt",
    avatar_bytes: bytes = None,
    full_name: str = "",
    username: str = "",
    show_profile: bool = True,
) -> bytes:
    """Рендер карточки помощи/статистики на фоне HELP_PHOTO_FID (1280x770).
    Наносит только динамические значения в заданные координаты."""
    import io
    import math

    # Загружаем фон через унифицированную функцию
    bg = await _load_bg_with_fallback("help_bg", HELP_PHOTO_FID)
    img = bg.copy()
    draw = ImageDraw.Draw(img, "RGBA")

    # Шрифты
    font_main = _font(42, bold=True)
    font_24h = _font(28, bold=True)
    font_name = _font(36, bold=True)
    font_username = _font(25, bold=False)

    # Цвета
    white = (255, 255, 255, 255)
    purple = (232, 207, 255, 255)  # #E8CFFF
    username_color = (200, 180, 255, 255)  # светло-фиолетовый

    import math

    # Рисуем звезду через ImageDraw.polygon
    def draw_star(draw: ImageDraw.Draw, cx: int, cy: int, size: int, fill: tuple):
        """Рисует правильную пятиконечную звезду."""
        # Внешний радиус = size/2, внутренний = size/2 * 0.382 (золотое сечение для звезды)
        outer_r = size / 2
        inner_r = outer_r * 0.382
        points = []
        for i in range(10):
            angle = -90 + i * 36  # начинаем сверху
            r = outer_r if i % 2 == 0 else inner_r
            x = cx + r * math.cos(math.radians(angle))
            y = cy + r * math.sin(math.radians(angle))
            points.append((x, y))
        draw.polygon(points, fill=fill)

    # Денежный символ после числа: звезда или белый "$" размером со звезду.
    # cx — центр символа, cy — оптический центр строки цифр.
    def draw_ccy_symbol(kind: str, left_x: float, cy: float, size_px: int, fill: tuple):
        gap = 4
        cx = left_x + gap + size_px / 2
        if kind == "star":
            draw_star(draw, cx, cy, size_px, fill=fill)
            return
        f = _font(max(8, int(size_px * 1.45)), bold=True)
        bb = draw.textbbox((0, 0), "$", font=f, anchor="lt")
        h = bb[3] - bb[1]
        if h:
            f = _font(max(8, int(size_px * 1.45 * size_px / h)), bold=True)
            bb = draw.textbbox((0, 0), "$", font=f, anchor="lt")
        gx = cx - (bb[0] + bb[2]) / 2
        gy = cy - (bb[1] + bb[3]) / 2
        draw.text((gx, gy), "$", font=f, fill=fill, anchor="lt")

    # Вертикальный центр глифа по реальному textbbox минус 2px (оптическая поправка)
    def glyph_cy(bb_top: int, bb_bot: int) -> float:
        return (bb_top + bb_bot) / 2 - 2

    # 1. Верхняя панель: аватар, имя, username
    # Аватар: X=128, Y=105, размер 178x178
    avatar_x, avatar_y, avatar_size = 128, 105, 178
    if avatar_bytes:
        try:
            avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            avatar_img = avatar_img.resize((avatar_size, avatar_size), Image.LANCZOS)
        except Exception:
            avatar_img = None
    else:
        avatar_img = None

    if show_profile and avatar_img:
        # Круглая маска для аватара
        mask = Image.new("L", (avatar_size, avatar_size), 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.ellipse((0, 0, avatar_size, avatar_size), fill=255)
        # Наложение аватара на основное изображение с маской
        img.paste(avatar_img, (avatar_x, avatar_y), mask)
    elif show_profile:
        # Заглушка: серый круг с силуэтом
        draw.ellipse(
            (avatar_x, avatar_y, avatar_x + avatar_size, avatar_y + avatar_size),
            fill=(80, 80, 80, 255)
        )
        # Силуэт человека
        cx = avatar_x + avatar_size // 2
        cy = avatar_y + avatar_size // 2
        head_r = int(avatar_size * 0.22)
        body_r = int(avatar_size * 0.35)
        draw.ellipse((cx - head_r, cy - head_r * 2.5, cx + head_r, cy - head_r * 0.5), fill=(120, 120, 120, 255))
        draw.ellipse((cx - body_r, cy - head_r * 0.5, cx + body_r, cy + body_r), fill=(120, 120, 120, 255))

    # Имя: X=360, Y=150, область 470x48
    name = _clean_name(full_name) if full_name else "Пользователь"
    name_font = font_name
    # Авто-уменьшение если не помещается
    while True:
        bbox = draw.textbbox((0, 0), name, font=name_font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw <= 470 and th <= 48:
            break
        current_size = getattr(name_font, "size", 36)
        if current_size <= 16:
            break
        name_font = _font(current_size - 1, bold=True)
    if show_profile:
        draw.text((360, 150), name, font=name_font, fill=white)

    # Username: X=360, Y=205, область 470x36
    if show_profile and username:
        uname_text = f"@{username}"
        uname_font = font_username
        while True:
            bbox = draw.textbbox((0, 0), uname_text, font=uname_font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            if tw <= 470 and th <= 36:
                break
            current_size = getattr(uname_font, "size", 25)
            if current_size <= 12:
                break
            uname_font = _font(current_size - 1, bold=False)
        draw.text((360, 205), uname_text, font=uname_font, fill=username_color)

    # Форматирование чисел с валютой
    def fmt_val(val: float, is_currency: bool) -> str:
        if is_currency:
            if ucur == "stars":
                stars = _floor_stars(val / USD_PER_STAR)
                return f"{stars:.2f}"
            else:
                return f"{_floor_usd(val):.2f}"
        else:
            return f"{val:,}"

    # Координаты основных значений (левый верхний угол текста) — выровнены по заголовкам
    main_pos = [
        (284, 412, total_users, False),        # Пользователи
        (882, 412, total_tasks, False),        # Задания
        (289, 617, total_earned_usd, True),    # Заработано
        (883, 617, total_withdrawn_usd, True), # Выведено
    ]

    # Подписи за 24ч на фоне (их позиции и текст) — используем для динамического позиционирования значений
    # dx — сдвиг группы "число+символ", min_x — минимальный левый край (защита от наложения на подпись в фоне)
    # Правые края подписей "За 24ч:" в нижних карточках замерены по фону: ~406 и ~1000
    label_24h = [
        (365, 466, "Новых за 24ч:", new_24h, False, 0, None),
        (920, 466, "За 24ч:", tasks_24h, False, 0, None),
        (365, 671, "За 24ч:", earned_24h_usd, True, -30, 412),
        (920, 671, "За 24ч:", withdrawn_24h_usd, True, -30, 1010),
    ]

    # Рисуем основные значения
    for x, y, val, is_curr in main_pos:
        text = fmt_val(val, is_curr)
        font = font_main
        color = white

        # Подгоняем размер шрифта
        while True:
            bbox = draw.textbbox((0, 0), text, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            if tw <= 300 and th <= 52:
                break
            current_size = getattr(font, "size", 42)
            if current_size <= 16:
                break
            new_size = current_size - 1
            font = _font(new_size, bold=True)

        draw.text((x, y), text, font=font, fill=color, anchor="lt")

        # Денежный символ сразу после числа — звезда (stars) или "$" (usdt), единая группа с числом
        if is_curr:
            bbox = draw.textbbox((x, y), text, font=font, anchor="lt")
            tw = bbox[2] - bbox[0]
            draw_ccy_symbol(
                "star" if ucur == "stars" else "dollar",
                x + tw, glyph_cy(bbox[1], bbox[3]), font.size, white)

    # Рисуем значения за 24ч: подпись слева (в фоне), значение у правой
    # направляющей карточки. Правая граница карточек ~712/1228, внутренний
    # отступ ~22px -> направляющие 684/1201. Число+симвал — одна группа.
    color_24h = purple
    guides = (634, 1151, 634, 1151)

    for idx, (label_x, label_y, label_text, val, is_curr, dx, min_x) in enumerate(label_24h):
        guide = guides[idx]
        label_bbox = draw.textbbox((0, 0), label_text, font=font_24h, anchor="lt")
        label_w = label_bbox[2] - label_bbox[0]
        min_start = label_x + label_w + 14

        if is_curr and ucur == "stars":
            text = f"{_floor_stars(val / USD_PER_STAR):.2f}"
        else:
            text = fmt_val(val, is_curr)

        font = font_24h
        while font.size > 20:
            bb = draw.textbbox((0, 0), text, font=font, anchor="lt")
            tw = bb[2] - bb[0]
            total_w = tw + ((4 + font.size) if is_curr else 0)
            if guide - total_w >= min_start:
                break
            font = _font(font.size - 1, bold=True)

        bb = draw.textbbox((0, 0), text, font=font, anchor="lt")
        tw = bb[2] - bb[0]
        sym_w = (4 + font.size) if is_curr else 0
        value_x = guide - tw - sym_w
        value_x = max(value_x, min_start)

        draw.text((value_x, label_y), text, font=font, fill=color_24h, anchor="lt")

        # Денежный символ в одной группе с числом: звезда приподнята на 2px
        if is_curr:
            bb2 = draw.textbbox((value_x, label_y), text, font=font, anchor="lt")
            tw2 = bb2[2] - bb2[0]
            cy = glyph_cy(bb2[1], bb2[3]) - (2 if ucur == "stars" else 0)
            draw_ccy_symbol(
                "star" if ucur == "stars" else "dollar",
                value_x + tw2, cy, font.size, white)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _clean_name(name: str) -> str:
    """Удаляет слова с @ (реклама), эмодзи, оставляет кириллицу/латиницу."""
    import re
    # Удаляем @-слова
    parts = [w for w in (name or "").split() if not w.startswith("@")]
    result = " ".join(parts) or (name or "user")
    # Удаляем эмодзи (символы выше Unicode Basic Multilingual Plane)
    result = re.sub(r'[\U00010000-\U0010FFFF]', '', result)
    return result if result.strip() else (name or "user")


_NAME_FOLD = str.maketrans({
    "𝐀": "A", "𝐁": "B", "𝐂": "C", "𝐃": "D", "𝐄": "E", "𝐅": "F", "𝐆": "G", "𝐇": "H",
    "𝐈": "I", "𝐉": "J", "𝐊": "K", "𝐋": "L", "𝐌": "M", "𝐍": "N", "𝐎": "O", "𝐏": "P",
    "𝐐": "Q", "𝐑": "R", "𝐒": "S", "𝐓": "T", "𝐔": "U", "𝐕": "V", "𝐖": "W", "𝐗": "X",
    "𝐘": "Y", "𝐙": "Z",
    "𝐚": "a", "𝐛": "b", "𝐜": "c", "𝐝": "d", "𝐞": "e", "𝐟": "f", "𝐠": "g", "𝐡": "h",
    "𝐢": "i", "𝐣": "j", "𝐤": "k", "𝐥": "l", "𝐦": "m", "𝐧": "n", "𝐨": "o", "𝐩": "p",
    "𝐪": "q", "𝐫": "r", "𝐬": "s", "𝐭": "t", "𝐮": "u", "𝐯": "v", "𝐰": "w", "𝐱": "x",
    "𝐲": "y", "𝐳": "z",
    "𝟎": "0", "𝟏": "1", "𝟐": "2", "𝟑": "3", "𝟒": "4", "𝟓": "5", "𝟔": "6", "𝟕": "7",
    "𝟖": "8", "𝟗": "9",
})


def _normalize_name_for_renders(name: str, draw: ImageDraw.Draw = None) -> str:
    """Имя для картинок: убрать @ и эмодзи, декоративные буквы свернуть. Пустое -> Аноним."""
    import re
    import unicodedata
    raw = (name or "").translate(_NAME_FOLD)
    raw = unicodedata.normalize("NFKD", raw)
    parts = [w for w in raw.split() if w and not w.startswith("@")]
    result = " ".join(parts)
    result = re.sub(r'[\U00010000-\U0010FFFF]', '', result)
    result = "".join(
        ch for ch in result
        if (ch.isascii() and (ch.isalnum() or ch in " ._-")) or ("\u0400" <= ch <= "\u04FF")
    )
    result = re.sub(r'\s+', ' ', result).strip(" ._-")
    return result or "Аноним"


def _floor_usd(v: float) -> float:
    """Округляет в меньшую сторону до 2 знаков после запятой (0.9994 -> 0.99)."""
    import math
    return math.floor(v * 100) / 100


def _floor_stars(v: float) -> float:
    """Округляет в меньшую сторону до 2 знаков для Stars."""
    import math
    return math.floor(v * 100) / 100


def _gradient(size, top, bottom):
    w, h = size
    strip = Image.new("RGB", (1, h))
    px = strip.load()
    for y in range(h):
        t = y / max(1, h - 1)
        px[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    return strip.resize((w, h)).convert("RGBA")


def _snow(img, draw, count=90):
    w, h = img.size
    for _ in range(count):
        x, y = random.randint(0, w - 1), random.randint(0, int(h * 0.75))
        r = random.randint(1, 3)
        a = random.randint(90, 220)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, a))


def _tree(draw, cx, base_y, scale, color):
    for i in range(3):
        w = int(150 * scale * (1 - i * 0.22))
        y0 = base_y - int(i * 95 * scale)
        y1 = y0 - int(110 * scale)
        draw.polygon([(cx - w // 2, y1), (cx + w // 2, y1), (cx, y0)], fill=color)
    draw.rectangle((cx - int(12 * scale), base_y - int(15 * scale), cx + int(12 * scale), base_y), fill=(60, 35, 15, 255))
    ty = base_y - int(3 * 110 * scale) - int(20 * scale)
    draw.polygon([(cx, ty - int(26 * scale)), (cx - int(14 * scale), ty + int(10 * scale)),
                  (cx + int(14 * scale), ty + int(10 * scale))], fill=(255, 210, 60, 255))


def _gift(draw, x, y, s, color):
    draw.rounded_rectangle((x, y, x + s, y + int(s * 0.75)), radius=6, fill=color)
    draw.rectangle((x + s // 2 - 5, y, x + s // 2 + 5, y + int(s * 0.75)), fill=(255, 255, 255, 200))
    draw.rectangle((x, y + int(s * 0.3), x + s, y + int(s * 0.3) + 8), fill=(255, 255, 255, 200))
    draw.arc((x + s // 2 - 14, y - 16, x + s // 2 + 14, y + 2), 0, 180, fill=(255, 255, 255, 220), width=4)


def _snowman(draw, cx, base_y, s):
    draw.ellipse((cx - s, base_y - 2 * s, cx + s, base_y), fill=(240, 245, 255, 235))
    draw.ellipse((cx - int(s * 0.66), base_y - 3.4 * s, cx + int(s * 0.66), base_y - 2 * s), fill=(240, 245, 255, 235))
    draw.ellipse((cx - int(s * 0.42), base_y - 4.4 * s, cx + int(s * 0.42), base_y - 3.2 * s), fill=(240, 245, 255, 235))
    draw.rectangle((cx - int(s * 0.5), base_y - 5.1 * s, cx + int(s * 0.5), base_y - 4.5 * s), fill=(20, 20, 30, 255))
    draw.rectangle((cx - int(s * 0.62), base_y - 5.5 * s, cx + int(s * 0.62), base_y - 5.1 * s), fill=(20, 20, 30, 255))
    draw.ellipse((cx - int(s * 0.3), base_y - 4.15 * s, cx - int(s * 0.05), base_y - 3.85 * s), fill=(20, 20, 30, 255))
    draw.ellipse((cx + int(s * 0.05), base_y - 4.15 * s, cx + int(s * 0.3), base_y - 3.85 * s), fill=(20, 20, 20, 255))
    draw.polygon([(cx + int(s * 0.3), base_y - 4.05 * s), (cx + int(s * 0.62), base_y - 3.9 * s),
                  (cx + int(s * 0.3), base_y - 3.75 * s)], fill=(255, 140, 0, 255))


_BG_CACHE = {}
_AVATAR_CACHE = {}
_BOT_ME = None
_AVATAR_TTL = 120
_TOP_TPL = {}
_WD_CARD_TPL_CACHE = {}
_PIGGY_TPL = {}
_PIGGY_RESULTS_TPL = {}


_STARS_ICON = None


def _load_bg_local(name: str) -> Image.Image | None:
    """Загрузить фон из локального assets/name.jpg с кэшированием."""
    if name in _BG_CACHE:
        return _BG_CACHE[name].copy()
    path = ASSETS_DIR / f"{name}.jpg"
    if path.exists():
        try:
            img = Image.open(path).convert("RGBA")
            _BG_CACHE[name] = img
            return img.copy()
        except Exception:
            pass
    return None


async def _load_bg_with_fallback(local_name: str, fid: str) -> Image.Image:
    """Сначала локальный файл, потом Telegram API."""
    img = _load_bg_local(local_name)
    if img is not None:
        return img
    if fid:
        from aiogram import Bot
        from aiogram.client.session.aiohttp import AiohttpSession
        session = AiohttpSession()
        temp_bot = Bot(token=TELEGRAM_BOT_TOKEN, session=session)
        try:
            file = await temp_bot.get_file(fid)
            data = await temp_bot.download_file(file.file_path)
            raw = data.read() if hasattr(data, "read") else data
            img = Image.open(io.BytesIO(raw)).convert("RGBA")
            return img
        except Exception:
            pass
        finally:
            await temp_bot.session.close()
    return Image.new("RGBA", (1280, 770), (0, 0, 0, 0))


def _stars_icon():
    global _STARS_ICON
    if _STARS_ICON is None:
        p = ASSETS_DIR / "stars_icon.png"
        try:
            _STARS_ICON = Image.open(p).convert("RGBA") if p.exists() else False
        except Exception:
            _STARS_ICON = False
    return _STARS_ICON or None


def _paste_icon(img, icon, x, y, size):
    ic = icon.resize((size, size), Image.LANCZOS)
    img.paste(ic, (int(x), int(y)), ic)


def _make_bg(ucur: str, w: int, h: int) -> Image.Image:
    tpl = ASSETS_DIR / f"tasks_bg_{ucur}.jpg"
    if tpl.exists():
        if ucur in _BG_CACHE:
            return _BG_CACHE[ucur].copy()
        src = Image.open(tpl).convert("RGBA")
        scale = max(w / src.width, h / src.height)
        src = src.resize((int(src.width * scale) + 1, int(src.height * scale) + 1))
        x = (src.width - w) // 2
        y = (src.height - h) // 2
        canvas = src.crop((x, y, x + w, y + h))
        _BG_CACHE[ucur] = canvas
        return canvas.copy()
    if ucur == "stars":
        img = _gradient((w, h), (4, 8, 24), (13, 31, 77))
        accent = (96, 165, 250)
        symbol = "★"
    else:
        img = _gradient((w, h), (3, 16, 10), (14, 61, 36))
        accent = (52, 211, 153)
        symbol = "$"
    draw = ImageDraw.Draw(img, "RGBA")
    _snow(img, draw)
    draw.rectangle((0, int(h * 0.82), w, h), fill=(0, 0, 0, 90))
    f_big = _font(360)
    tb = draw.textbbox((0, 0), symbol, font=f_big)
    draw.text((int(w * 0.62) - (tb[2] - tb[0]) // 2, int(h * 0.16)), symbol,
              font=f_big, fill=(*accent, 60))
    _tree(draw, int(w * 0.78), int(h * 0.86), 1.15, (16, 90, 50, 255) if ucur != "stars" else (18, 60, 140, 255))
    if ucur == "stars":
        _snowman(draw, int(w * 0.88), int(h * 0.88), 46)
    _gift(draw, int(w * 0.55), int(h * 0.9), 70, (140, 40, 60, 255))
    _gift(draw, int(w * 0.62), int(h * 0.93), 55, (40, 80, 160, 255))
    _gift(draw, int(w * 0.68), int(h * 0.885), 48, (170, 120, 30, 255))
    return img


async def _bot_me():
    global _BOT_ME
    if _BOT_ME is None:
        _BOT_ME = await bot.me()
    return _BOT_ME


async def _avatar(user_id: int):
    """(raw_bytes|None, file_unique_id|None). Кэш по file_unique_id —
    скачивание только при смене аватара, проверка раз в _AVATAR_TTL сек."""
    ent = _AVATAR_CACHE.get(user_id)
    if ent and time.time() - ent[2] < _AVATAR_TTL:
        return ent[1], ent[0]
    try:
        ph = await bot.get_user_profile_photos(user_id, limit=1)
        photos = ph.photos[0] if ph and ph.photos else []
        if not photos:
            _AVATAR_CACHE[user_id] = (None, None, time.time())
            return None, None
        p = photos[-1]
        if ent and ent[0] == p.file_unique_id:
            _AVATAR_CACHE[user_id] = (ent[0], ent[1], time.time())
            return ent[1], ent[0]
        f = await bot.get_file(p.file_id)
        data = await bot.download_file(f.file_path)
        raw = data.read() if hasattr(data, "read") else data
        _AVATAR_CACHE[user_id] = (p.file_unique_id, raw, time.time())
        return raw, p.file_unique_id
    except Exception:
        return (ent[1], ent[0]) if ent else (None, None)


def _circle_avatar(raw, size: int, fallback_letter: str, color):
    if raw:
        try:
            im = Image.open(io.BytesIO(raw)).convert("RGBA").resize((size, size))
        except Exception:
            raw = None
    if not raw:
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((0, 0, size - 1, size - 1), fill=color)
        f = _font(int(size * 0.45))
        t = fallback_letter.upper()[:1] or "?"
        bb = d.textbbox((0, 0), t, font=f)
        d.text(((size - (bb[2] - bb[0])) / 2, (size - (bb[3] - bb[1])) / 2 - bb[1]), t,
               font=f, fill=(255, 255, 255, 255))
        return im
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def draw_user_header(img, avatar_raw, full_name, username,
                     ax, ay, av_size, gap, name_size, user_size,
                     accent, rings=None, glow_rgb=None,
                     name_color=(255, 255, 255, 255),
                     sub_color=(195, 205, 220, 255),
                     sub_text=None, max_text_w=660):
    """Аватар + свечение + кольца + блок имя/@username.
    Все координаты и размеры — в px итогового изображения.
    Текст x = ax + av_size + gap; блок центрируется по вертикали аватара."""
    draw = ImageDraw.Draw(img, "RGBA")
    if glow_rgb:
        pad = int(av_size * 0.4)
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse(
            (ax - pad, ay - pad, ax + av_size + pad, ay + av_size + pad),
            fill=glow_rgb)
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(int(av_size * 0.22))))
    letter = (full_name or username or "U")[:1]
    ava = _circle_avatar(avatar_raw, av_size, letter, accent)
    img.paste(ava, (ax, ay), ava)
    if rings:
        pad = max(d + w for d, w, _ in rings) + 3
        ring = Image.new("RGBA", (av_size + pad * 2, av_size + pad * 2), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring)
        for d, w, col in rings:
            rd.ellipse((pad - d - w, pad - d - w,
                        av_size + pad + d, av_size + pad + d),
                       outline=col, width=w)
        img.paste(ring, (ax - pad, ay - pad), ring)

    tx = ax + av_size + gap
    acy = ay + av_size // 2
    name = full_name or username or "user"
    f_name = _fit_font(draw, name, name_size, max_text_w)
    uname = sub_text if sub_text is not None else (f"@{username}" if username else "")
    f_user = _fit_font(draw, uname, user_size, max_text_w, bold=False) if uname else None
    nb = draw.textbbox((0, 0), "Ag", font=f_name, anchor="ls")
    nh = nb[3] - nb[1]
    line_gap = int(user_size * 0.35)
    uh = ub = 0
    if f_user:
        ub = draw.textbbox((0, 0), "Ag", font=f_user, anchor="ls")
        uh = ub[3] - ub[1]
    top = acy - (nh + (line_gap + uh if uh else 0)) // 2
    name_base = top - nb[1]
    draw.text((tx, name_base), _truncate(name, f_name, max_text_w, draw),
              font=f_name, fill=name_color, anchor="ls")
    if f_user:
        u_base = top + nh + line_gap - ub[1]
        draw.text((tx, u_base), _truncate(uname, f_user, max_text_w, draw),
                  font=f_user, fill=sub_color, anchor="ls")


async def render_card(user: dict, bot_me, ucur: str, balance_usd: float,
                      uav, bav, held_usd: float = 0.0) -> bytes:
    W, H = 1200, 640
    img = _make_bg(ucur, W, H)
    draw = ImageDraw.Draw(img, "RGBA")
    accent = (52, 211, 153, 255) if ucur == "usdt" else (255, 181, 46, 255)

    av_size = 116
    sub = f"@{user['username']}" if user["username"] else f"id {user['user_id']}"
    draw_user_header(
        img, uav[0], user["full_name"], user["username"],
        36, 30, av_size, gap=20, name_size=36, user_size=24,
        accent=accent, rings=[(7, 4, accent)],
        name_color=(255, 255, 255, 255), sub_color=(200, 215, 230, 255),
        sub_text=sub, max_text_w=620)

    draw.text((56, 238), "БАЛАНС", font=_font(28), fill=(170, 200, 190, 255))
    f_bal = _font(96)
    if ucur == "stars":
        bal_txt = f"{_floor_stars(balance_usd / USD_PER_STAR):.2f}"
    else:
        bal_txt = f"{_floor_usd(balance_usd):.2f}$"
    bb = draw.textbbox((52, 280), bal_txt, font=f_bal)
    draw.text((52, 280), bal_txt, font=f_bal, fill=accent)
    if ucur == "stars":
        ic = _stars_icon()
        if ic is not None:
            isz = 64
            _paste_icon(img, ic, bb[2] + 14, (bb[1] + bb[3]) // 2 - isz // 2, isz)
    f_sub = _font(34)
    chk = balance_usd + held_usd
    if ucur == "stars":
        lbl, tgt = _check_stars(chk / USD_PER_STAR)
        rem = tgt - chk / USD_PER_STAR
        check_txt = f"до {lbl} {_trim2(tgt)}"
        draw.text((56, 420), check_txt, font=f_sub, fill=(225, 240, 235, 255))
        ic = _stars_icon()
        subs_n = max(1, round(rem * USD_PER_STAR / SUB_PAYOUT_USD))
        tail_txt = f"  ≈  {subs_n} подписок"
        wtxt = draw.textlength(check_txt, font=f_sub)
        bb2 = draw.textbbox((56, 420), check_txt, font=f_sub)
        icon_x = 56 + wtxt + 10
        if ic is not None:
            isz = 36
            _paste_icon(img, ic, icon_x,
                        (bb2[1] + bb2[3]) // 2 - isz // 2, isz)
            tail_x = icon_x + isz + 8
        else:
            tail_x = icon_x
        draw.text((tail_x, 420), tail_txt, font=f_sub, fill=(225, 240, 235, 255))
    else:
        tgt = _check_usd(chk)
        rem = tgt - chk
        subs_n = max(1, round(rem / SUB_PAYOUT_USD))
        check_txt = f"до чека {_trim2(tgt)}$  ≈  {subs_n} подписок"
        draw.text((56, 420), check_txt, font=f_sub, fill=(225, 240, 235, 255))

    bav_size = 76
    bav_av = _circle_avatar(bav[0], bav_size + 8, bot_me.first_name or "B", (120, 120, 140, 255))
    bx, by = 40, H - 140
    img.paste(bav_av, (bx, by), bav_av)
    bname = _truncate(bot_me.first_name or bot_me.username or "Bot", _font(30), 480, draw)
    draw.text((bx + bav_size + 18, by + 8), bname, font=_font(30), fill=(255, 255, 255, 255))
    bsub = f"@{bot_me.username}" if bot_me.username else ""
    if bsub:
        draw.text((bx + bav_size + 18, by + 48), bsub, font=_font(24), fill=(190, 205, 220, 255))

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _kb(ucur: str, paid_usd: float, piggy: tuple | None = None) -> InlineKeyboardMarkup:
    paid_txt = fmt_money(paid_usd, ucur)
    rows = [[InlineKeyboardButton(
        text=f"Задания: ≈ {fmt_per_channel(ucur)} за канал",
        callback_data="tasks", style="success",
        icon_custom_emoji_id="5346207434148980520")]]
    if piggy:
        title, reward = piggy
        rows.append([InlineKeyboardButton(
            text=f"{_piggy_nominative(title)} • {reward}" if reward else _piggy_nominative(title),
            callback_data="piggy",
            style="primary", icon_custom_emoji_id="5345916304085790027")])
    rows += [
        [
            InlineKeyboardButton(text="Профиль", callback_data="profile",
                                 icon_custom_emoji_id="5348085180965888383"),
            InlineKeyboardButton(text="Рефералка", callback_data="ref",
                                 icon_custom_emoji_id="5345899231590789685"),
        ],
        [
            InlineKeyboardButton(text="Топ игроков", callback_data="top",
                                 icon_custom_emoji_id="5348375383316146088"),
            InlineKeyboardButton(text="Помощь", callback_data="help",
                                 icon_custom_emoji_id="5348109529135490689"),
        ],
    ]
    if CHANNEL_URL:
        rows.append([InlineKeyboardButton(
            text=f"Выплачено игрокам: {paid_txt}", url=CHANNEL_URL,
            icon_custom_emoji_id="5348583388582292332")])
    else:
        rows.append([InlineKeyboardButton(
            text=f"Выплачено игрокам: {paid_txt}", callback_data="paid_out",
            icon_custom_emoji_id="5348583388582292332")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _rich_html(bot_me, user: dict, ucur: str, balance_usd: float, paid_usd: float,
               held_usd: float = 0.0) -> str:
    bname = escape(bot_me.first_name or bot_me.username or "Tasks")
    full = escape(user["full_name"] or user["username"] or "друг")
    bal = fmt_rich(balance_usd, ucur)
    held = fmt_rich(held_usd, ucur)
    chan = f'<a href="{CHANNEL_URL}">в канале</a>' if CHANNEL_URL else "канале"
    chk = balance_usd + held_usd
    check_emoji = EMOJI['check']
    wallet_emoji = EMOJI['wallet']
    clock_emoji = EMOJI['clock']
    eyes_emoji = EMOJI['eyes']
    rocket_emoji = EMOJI['rocket']
    if ucur == "stars":
        lbl, tgt = _check_stars(chk / USD_PER_STAR)
        rem = tgt - chk / USD_PER_STAR
        subs_n = max(1, round(rem * USD_PER_STAR / SUB_PAYOUT_USD))
        check_row = (f'<tr><td><b>{check_emoji} До {lbl} {_trim2(tgt)} {E_STAR}</b></td>'
                     f'<td align="right"><b>≈ {subs_n} подписок</b></td></tr>')
    else:
        tgt = _check_usd(chk)
        rem = tgt - chk
        subs_n = max(1, round(rem / SUB_PAYOUT_USD))
        check_row = (f'<tr><td><b>{check_emoji} До чека {_trim2(tgt)}$</b></td>'
                     f'<td align="right"><b>≈ {subs_n} подписок</b></td></tr>')
    return (
        '<img src="tg://photo?id=card"/>'
        f'<h1>{bname}</h1>'
        f'<b>С возвращением, {full}!</b>'
        '<table compact>'
        f'<tr><td><b>{wallet_emoji} Баланс</b></td><td align="right"><b>{bal}</b></td></tr>'
        f'<tr><td><b>{clock_emoji} На удержании</b></td><td align="right"><b>{held}</b></td></tr>'
        f'{check_row}'
        '</table>'
        f'<b>{eyes_emoji} Задания, профиль и рефералка — кнопками ниже</b><br><br>'
        f'<b>{rocket_emoji} Все выплаты бота — {chan}</b>'
    )


_FID_MEM = {}


async def _fid_get(key: str) -> str:
    if key in _FID_MEM:
        return _FID_MEM[key]
    try:
        async with connect_db() as db:
            cur = await db.execute("SELECT v FROM kv WHERE k=?", (key,))
            row = await cur.fetchone()
            v = row[0] if row else ""
            if v:
                _FID_MEM[key] = v
            return v
    except Exception:
        return ""


async def _fid_put(key: str, fid: str):
    _FID_MEM[key] = fid
    try:
        async with connect_db() as db:
            await db.execute(
                "INSERT INTO kv(k,v) VALUES(?,?) "
                "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (key, fid))
            await db.commit()
    except Exception:
        pass



async def _send_rich_photo(
    chat_id: int,
    html: str,
    png: bytes,
    fname: str,
    media_id: str,
    kb,
    plain: str = ""
) -> Message:
    """Отправка Rich Message с фото и кэшированием file_id."""

    import hashlib

    fkey = f"fid:{media_id}:{hashlib.md5(png).hexdigest()}"
    fid = await _fid_get(fkey)

    media = InputMediaPhoto(
        media=fid or BufferedInputFile(png, fname)
    )

    # Отправляем именно Rich Message.
    # Не переключаемся на обычный send_photo,
    # поскольку он теряет rich-разметку.
    sent = await bot.send_rich_message(
        chat_id,
        InputRichMessage(
            html=_rh(html),
            media=[
                InputRichMessageMedia(
                    id=media_id,
                    media=media
                )
            ]
        ),
        reply_markup=kb
    )

    # Сохраняем file_id для последующих отправок.
    if not fid:
        ph = getattr(sent, "photo", None)
        if ph:
            await _fid_put(fkey, ph[-1].file_id)

    return sent



async def send_main_card(chat_id: int, user: dict):
    _t0 = time.time()
    ucur = user["currency"] or "usdt"
    bot_me = await _bot_me()

    async def _main_id():
        async with connect_db() as db:
            cur = await db.execute("SELECT main_msg_id FROM users WHERE user_id = ?",
                                   (user["user_id"],))
            return (await cur.fetchone())

    paid, mrow, avs, pev = await asyncio.gather(
        paid_total_usd(), _main_id(),
        asyncio.gather(_avatar(user["user_id"]), _avatar(bot_me.id)),
        _piggy_current())
    _tick("main.gather", _t0)
    old_msg_id = mrow[0] if mrow else 0
    if old_msg_id:
        try:
            await bot.delete_message(chat_id, old_msg_id)
        except Exception:
            pass
    uav, bav = avs
    avail, held = _avail(user), _held(user)
    png = await render_card(user, bot_me, ucur, avail, uav, bav, held)
    _tick("main.render", _t0)
    html = _rich_html(bot_me, user, ucur, avail, paid, held)
    piggy = ((pev[2], fmt_compact(pev[6], ucur))
             if pev else ("Копилка", ""))
    kb = _kb(ucur, paid, piggy)
    chan = f'<a href="{CHANNEL_URL}">канале</a>' if CHANNEL_URL else "канале"
    chk = avail + held
    if ucur == "stars":
        lbl, tgt = _check_stars(chk / USD_PER_STAR)
        rem = tgt - chk / USD_PER_STAR
        subs_n = max(1, round(rem * USD_PER_STAR / SUB_PAYOUT_USD))
        check_line = f"До {lbl} {_trim2(tgt)} {E_STAR} ≈ {subs_n} подписок\n\n"
    else:
        tgt = _check_usd(chk)
        rem = tgt - chk
        subs_n = max(1, round(rem / SUB_PAYOUT_USD))
        check_line = f"До чека {_trim2(tgt)}$ ≈ {subs_n} подписок\n\n"
    plain = (
        f"{bot_me.first_name or 'Tasks'}\n"
        f"С возвращением, {user['full_name'] or 'друг'}!\n\n"
        f"Баланс: {fmt_rich(avail, ucur)}\n"
        f"На удержании: {fmt_rich(held, ucur)}\n"
        f"{check_line}"
        f"Все выплаты бота — в {chan}"
    )
    sent = await _send_rich_photo(chat_id, html, png, "card.png", "card", kb, plain)
    _LAST_EDIT[sent.message_id] = _edit_sig(html, png, kb)
    _tick("main.send", _t0)
    async with connect_db() as db:
        await db.execute("UPDATE users SET main_msg_id = ? WHERE user_id = ?",
                         (sent.message_id, user["user_id"]))
        await db.commit()


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    user_id = message.from_user.id
    username = message.from_user.username
    full_name = " ".join(filter(None, [
        message.from_user.first_name, message.from_user.last_name])).strip() or None

    await state.clear()
    try:
        await bot.delete_message(message.chat.id, message.message_id)
    except Exception:
        pass

    referrer_id = None
    parts = (message.text or "").split()
    if len(parts) > 1:
        arg = parts[1]
        if arg.startswith("ref_"):
            arg = arg[4:]
        if arg.isdigit():
            if int(arg) != user_id:
                referrer_id = int(arg)
        elif arg:
            async with connect_db() as db:
                cur = await db.execute(
                    "SELECT user_id FROM users WHERE ref_code=?", (arg,))
                row = await cur.fetchone()
            if row and row[0] != user_id:
                referrer_id = row[0]

    async with connect_db() as db:
        cur = await db.execute("SELECT user_id, currency FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row:
            await db.execute(
                """INSERT INTO users (user_id, username, full_name, currency, balance, referrer_id, created_at)
                   VALUES (?, ?, ?, NULL, 0, ?, ?)
                   ON CONFLICT(user_id) DO UPDATE SET
                       username=excluded.username,
                       full_name=excluded.full_name,
                       referrer_id=COALESCE(NULLIF(users.referrer_id, ''), excluded.referrer_id)""",
                (user_id, username, full_name, referrer_id, int(time.time())))
        else:
            await db.execute(
                "UPDATE users SET username = ?, full_name = ? WHERE user_id = ?",
                (username, full_name, user_id))
        await db.commit()

    user = await get_user(user_id)
    if not user:
        return

    if user["currency"] is None:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Звезды", callback_data="set_currency_stars",
                                 icon_custom_emoji_id=CUR_ICON["stars"]),
            InlineKeyboardButton(text="USDT", callback_data="set_currency_usdt",
                                 icon_custom_emoji_id=CUR_ICON["usdt"]),
        ]])
        await message.answer(
            "<b><tg-emoji emoji-id=\"5348235921433080508\">🔄</tg-emoji> Выберите желаемую валюту</b>\n\n"
            "<tg-emoji emoji-id=\"5346034969737208590\">⚙️</tg-emoji> <code>Позже можно сменить в настройках</code>",
            parse_mode="HTML",
            reply_markup=kb)
        return

    await send_main_card(message.chat.id, user)


@dp.callback_query(F.data == "notif_close")
async def notif_close(callback: CallbackQuery):
    try:
        await callback.message.delete()
    except Exception:
        pass
    _answer_soon(callback)


@dp.message(Command("test_piggy_win"))
async def cmd_test_piggy_win(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    args = (message.text or "").split()
    if len(args) < 2:
        await message.answer("<b>Usage: /test_piggy_win &lt;place&gt; [period]</b>", parse_mode="HTML")
        return
    try:
        place = int(args[1])
    except ValueError:
        await message.answer("<b>Place must be a number (1-5)</b>", parse_mode="HTML")
        return
    if place < 1 or place > 5:
        await message.answer("<b>Place must be 1-5</b>", parse_mode="HTML")
        return
    period = args[2] if len(args) > 2 else "Новогодняя"
    reward_usd = 1.2345
    ucur = "stars"
    reward_text = f"{reward_usd / USD_PER_STAR:.2f} {E_STAR}" if ucur == "stars" else f"{reward_usd:.4f} {E_USDT}"
    html = (
        f'<tg-emoji emoji-id="5348375383316146088">🏆</tg-emoji> <b>Поздравляем!</b><br><br>'
        f'<tg-emoji emoji-id="5348035114532122116">🚀</tg-emoji> <b>Вы заняли {place} место в {period} копилочке!</b><br><br>'
        f'<tg-emoji emoji-id="5345916304085790027">🎁</tg-emoji> <b>На баланс начислено {reward_text}</b>'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Закрыть", callback_data="notif_close",
                             style="danger",
                             icon_custom_emoji_id="5346162259682960806")
    ]])
    try:
        await bot.send_rich_message(
            message.from_user.id,
            InputRichMessage(html=_rh(html)),
            reply_markup=kb,
            message_effect_id="5046509860389126442")
        await message.answer("<b>✅ Test message sent with 🎉 effect</b>", parse_mode="HTML")
    except Exception as e:
        await message.answer(f"<b>Error: {e}</b>", parse_mode="HTML")


@dp.callback_query(F.data.in_({"set_currency_stars", "set_currency_usdt"}))
async def set_currency_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    ucur = "usdt" if callback.data == "set_currency_usdt" else "stars"
    _answer_soon(callback)
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT currency, referrer_id FROM users WHERE user_id = ?", (user_id,))
        old = await cur.fetchone()
        await db.execute("UPDATE users SET currency = ? WHERE user_id = ?", (ucur, user_id))
        chain = []
        if old and old[0] is None and old[1]:
            cur_uid = old[1]
            for lvl in (1, 2, 3):
                if not cur_uid:
                    break
                cur = await db.execute(
                    "SELECT referrer_id, ref_notifications_enabled FROM users WHERE user_id = ?",
                    (cur_uid,))
                row = await cur.fetchone()
                if not row:
                    break
                enabled = bool(row[1]) if row[1] is not None else True
                chain.append((lvl, cur_uid, enabled))
                cur_uid = row[0]
            if chain:
                await db.execute(
                    "UPDATE users SET referrals = referrals + 1 WHERE user_id = ?",
                    (chain[0][1],))
        await db.commit()
    if chain:
        uname = callback.from_user.username
        dname = callback.from_user.first_name or (f"@{uname}" if uname else str(user_id))
        dname = " ".join(w for w in dname.split() if not w.startswith("@")) or str(user_id)
        dlink = f"https://t.me/{uname}" if uname else f"tg://user?id={user_id}"
        dname_html = f'<a href="{dlink}">{escape(dname)}</a>'
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Закрыть", callback_data="notif_close",
                                 style="danger",
                                 icon_custom_emoji_id="5346162259682960806")]])
        for lvl, rid, enabled in chain:
            if not enabled:
                continue
            pct = int(REF_PCTS[lvl] * 100)
            try:
                await bot.send_message(
                    rid,
                    f'<tg-emoji emoji-id="5348085180965888383">👤</tg-emoji> '
                    f"<b>Новый реферал {lvl} уровня — {dname_html}</b>\n\n"
                    f'<tg-emoji emoji-id="5345916304085790027">🎁</tg-emoji> '
                    f"<b>Теперь вы получаете {pct}% с выполнения его заданий!</b>",
                    parse_mode="HTML", reply_markup=kb)
            except Exception:
                pass
    try:
        await callback.message.delete()
    except Exception:
        pass
    user = await get_user(user_id)
    if user:
        await send_main_card(callback.message.chat.id, user)


@dp.message(F.photo)
async def photo_file_id(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    fid = message.photo[-1].file_id
    print(f"photo file_id from {message.from_user.id}: {fid}")
    await message.answer(f"<code>{fid}</code>", parse_mode="HTML")


_TG_EMOJI_RE = re.compile(r'<tg-emoji[^>]*>(.*?)</tg-emoji>')


def _plain(html_text: str) -> str:
    return _TG_EMOJI_RE.sub(r"\1", html_text)


def _rh(t: str) -> str:
    """Return HTML as-is for Telegram rich messages."""
    return t


async def _earn_stats(day_ago: int) -> tuple:
    """(done, done_24h, earned_usd, earned_24h_usd) из credits —
    живые значения: отписка (clawed) сама уменьшает счётчики."""
    try:
        async with connect_db() as db:
            cur = await db.execute(
                "SELECT COUNT(*) FROM credits WHERE kind='task' AND status != 'clawed'")
            done = (await cur.fetchone())[0]
            cur = await db.execute(
                "SELECT COALESCE(SUM(amount_usd),0) FROM credits WHERE status != 'clawed'")
            earned = (await cur.fetchone())[0]
            cur = await db.execute(
                "SELECT COUNT(*) FROM credits WHERE kind='task' AND status != 'clawed' "
                "AND created_at >= ?", (day_ago,))
            done_24 = (await cur.fetchone())[0]
            cur = await db.execute(
                "SELECT COALESCE(SUM(amount_usd),0) FROM credits "
                "WHERE status != 'clawed' AND created_at >= ?", (day_ago,))
            earned_24 = (await cur.fetchone())[0]
        return done or 0, done_24 or 0, earned or 0.0, earned_24 or 0.0
    except Exception as e:
        print(f"earn stats error: {e}")
        return 0, 0, 0.0, 0.0


async def render_admin_dash_card(s: dict) -> bytes:
    """Админ-дашборд: та же help-карточка с профилем бота, админские суммы."""
    bot_me = await _bot_me()
    avatar_bytes = None
    try:
        avatar_data = await _avatar(bot_me.id)
        if avatar_data:
            avatar_bytes = avatar_data[0]
    except Exception:
        pass
    return await render_help_card(
        total_users=s["total_users"],
        new_24h=s["new_24h"],
        total_tasks=s["tasks_done"],
        tasks_24h=s["tasks_done_24h"],
        total_earned_usd=s["users_earned_usd"],
        earned_24h_usd=s["earned_24h_usd"],
        total_withdrawn_usd=s["total_withdrawn_usd"],
        withdrawn_24h_usd=s["wd_24h_usd"],
        ucur="usdt",
        avatar_bytes=avatar_bytes,
        full_name=bot_me.first_name or "FLOWLY",
        username=bot_me.username or "",
        show_profile=True,
    )


HELP_PHOTO_FID = "AgACAgIAAxkBAAIEpmscHDDiRLHyBcA3akCSSE9EdQW_AALoJmsbHaLhSITsR5J0N2XeAQADAgADeQADPQQ"



@dp.callback_query(F.data == "help")
async def help_screen(callback: CallbackQuery):
    user_id = callback.from_user.id
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    day_ago = int(time.time()) - 86400

    async with connect_db() as db:
        cur = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cur.fetchone())[0]
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE created_at >= ?", (day_ago,))
        new_24h = (await cur.fetchone())[0]
        cur = await db.execute(
            "SELECT COALESCE(SUM(amount_usd),0) FROM withdrawals WHERE status='paid'")
        total_wd = (await cur.fetchone())[0] or 0.0
        cur = await db.execute(
            "SELECT COALESCE(SUM(amount_usd),0) FROM withdrawals "
            "WHERE status='paid' AND created_at >= ?", (day_ago,))
        wd_24h = (await cur.fetchone())[0] or 0.0
        cur = await db.execute(
            "SELECT ref_notifications_enabled FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        notif = row[0] if row else 1
        
        cur = await db.execute(
            "SELECT COUNT(*) FROM credits WHERE kind='task' AND status != 'clawed'")
        total_tasks = (await cur.fetchone())[0] or 0
        cur = await db.execute(
            "SELECT COUNT(*) FROM credits WHERE kind='task' AND status != 'clawed' AND created_at >= ?", (day_ago,))
        tasks_24h = (await cur.fetchone())[0] or 0

    done, done_24, earned, earned_24 = await _earn_stats(day_ago)
    user = await get_user(user_id)
    ucur = (user or {}).get("currency") or "usdt"
    notif_icon = "5260325873688518261" if notif else "5258267368877989660"
    
    bot_me = await _bot_me()
    bname = escape(bot_me.first_name or bot_me.username or "Tasks")
    _t0 = _tick("help.db+me", time.time())

    # Get bot's avatar (cached by file_unique_id)
    avatar_bytes = None
    full_name = bot_me.first_name or "Tasks"
    username = bot_me.username or ""
    try:
        avatar_data = await _avatar(bot_me.id)
        if avatar_data:
            avatar_bytes = avatar_data[0]
    except Exception:
        pass
    _t0 = _tick("help.avatar", _t0)

    # Generate help card with stats rendered on background
    png = await render_help_card(
        total_users=total_users,
        new_24h=new_24h,
        total_tasks=done,
        tasks_24h=done_24,
        total_earned_usd=earned,
        earned_24h_usd=earned_24,
        total_withdrawn_usd=total_wd,
        withdrawn_24h_usd=wd_24h,
        ucur=ucur,
        avatar_bytes=avatar_bytes,
        full_name=full_name,
        username=username,
    )
    _t0 = _tick("help.render", _t0)
    
    html = f'<img src="tg://photo?id=help"/><h1>{bname}</h1>'
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="Поддержка 24/7",
            url=f"https://t.me/{ADMIN_USERNAME}", icon_custom_emoji_id="5348085180965888383")],
        [
            InlineKeyboardButton(
                text="Новости",
                url="https://t.me/FLOWLYnews", icon_custom_emoji_id="5348262829403188108"),
            InlineKeyboardButton(
                text="Выплаты",
                url="https://t.me/FLOWLYcash", icon_custom_emoji_id="5348035114532122116"),
        ],
        [InlineKeyboardButton(
            text="Уведомления",
            callback_data="toggle_notifications",
            icon_custom_emoji_id=notif_icon)],
        [InlineKeyboardButton(
            text="Валюта",
            callback_data="toggle_currency",
            icon_custom_emoji_id=CUR_ICON.get(ucur, CUR_ICON["stars"]))],
        [InlineKeyboardButton(
            text="Назад",
            callback_data="back",
            icon_custom_emoji_id="5258236805890710909")],
    ])
    
    # Edit with rich message - single edit with BufferedInputFile
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            rich_message=InputRichMessage(
                html=_rh(html),
                media=[InputRichMessageMedia(id="help", media=InputMediaPhoto(media=BufferedInputFile(png, "help.jpg")))]
            ),
            reply_markup=kb
        )
        _LAST_EDIT.pop(msg_id, None)
    except Exception as e:
        print(f"help edit failed: {e}")
    _tick("help.edit", _t0)
    _answer_soon(callback)






@dp.callback_query(F.data == "toggle_currency")
async def toggle_currency(callback: CallbackQuery):
    user_id = callback.from_user.id
    user = await get_user(user_id)
    ucur = (user or {}).get("currency") or "usdt"
    new_cur = "stars" if ucur == "usdt" else "usdt"
    async with connect_db() as db:
        await db.execute("UPDATE users SET currency = ? WHERE user_id = ?", (new_cur, user_id))
        await db.commit()
    label = "USDT" if new_cur == "usdt" else "Звёзды"
    await callback.answer(f"Валюта: {label}", show_alert=False)
    await help_screen(callback)


@dp.callback_query(F.data == "toggle_notifications")
async def toggle_notifications(callback: CallbackQuery):
    user_id = callback.from_user.id
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT ref_notifications_enabled FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        current = row[0] if row else 1
        new_value = 0 if current else 1
        await db.execute(
            "UPDATE users SET ref_notifications_enabled = ? WHERE user_id = ?",
            (new_value, user_id))
        await db.commit()
    if new_value:
        await callback.answer("🔔 Уведомления о приглашении новых рефералов включены", show_alert=True)
    else:
        await callback.answer("🔕 Уведомления о приглашении новых рефералов отключены", show_alert=True)
    await help_screen(callback)




def _answer_soon(callback) -> None:
    async def _a():
        try:
            await callback.answer()
        except Exception:
            pass
    asyncio.ensure_future(_a())


@dp.callback_query(F.data == "back")
async def back_to_card(callback: CallbackQuery):
    _answer_soon(callback)

    user = await get_user(callback.from_user.id)
    if not user:
        return

    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    uid = user["user_id"]
    ucur = user.get("currency") or "usdt"

    bot_me = await _bot_me()

    paid, pev, avs = await asyncio.gather(
        paid_total_usd(), _piggy_current(),
        asyncio.gather(_avatar(uid), _avatar(bot_me.id)))
    uav, bav = avs
    _t0 = _tick("back.avatar", time.time())

    avail = _avail(user)
    held = _held(user)

    png = await render_card(
        user, bot_me, ucur, avail, uav, bav, held
    )
    _t0 = _tick("back.render", _t0)

    html = _rich_html(
        bot_me, user, ucur, avail, paid, held
    )

    piggy = (
        (pev[2], fmt_compact(pev[6], ucur))
        if pev else ("Копилка", "")
    )

    kb = _kb(ucur, paid, piggy)

    import hashlib
    sig = _edit_sig(html, png, kb)
    if _LAST_EDIT.get(msg_id) == sig:
        return
    fkey = f"fid:card:{hashlib.md5(png).hexdigest()}"
    fid = await _fid_get(fkey)
    media = InputMediaPhoto(media=fid or BufferedInputFile(png, "card.jpg"))
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            rich_message=InputRichMessage(
                html=_rh(html),
                media=[
                    InputRichMessageMedia(
                        id="card",
                        media=media
                    )
                ]
            ),
            reply_markup=kb
        )
        _LAST_EDIT[msg_id] = sig
        _t0 = _tick("back.edit", _t0)

        async with connect_db() as db:
            await db.execute(
                "UPDATE users SET main_msg_id = ? WHERE user_id = ?",
                (msg_id, uid)
            )
            await db.commit()

        return

    except Exception as e:
        logging.exception("Rich Message edit failed: %s", e)
        return


def _rich_to_plain(html_text: str) -> str:
    t = re.sub(r"<br\s*/?>", "\n", html_text)
    return re.sub(r"<[^>]+>", "", t)


@dp.callback_query(F.data == "ref")
async def ref_screen(callback: CallbackQuery):
    uid = callback.from_user.id
    user = await get_user(uid) or {}
    ucur = user.get("currency") or "usdt"
    async with connect_db() as db:
        _, _, _children = await _ref_graph()
        rows = _descendants(_children, uid)
        cur = await db.execute(
            "SELECT COALESCE(SUM(amount_usd),0) FROM credits "
            "WHERE user_id=? AND kind='ref' AND status != 'clawed'", (uid,))
        total_earned = (await cur.fetchone())[0] or 0.0
    by_level = {1: [], 2: [], 3: []}
    for depth, rid in rows:
        if depth in by_level:
            by_level[depth].append(rid)

    bot_me = await _bot_me()
    code = await _ref_code(user)
    invite = (f"https://t.me/{bot_me.username}?start=ref_{code}"
              if bot_me.username and code else "")
    lvl_names = {1: "1 уровень", 2: "2 уровень", 3: "3 уровень"}
    lines = [f"{EMOJI['sparkles']} <b>3 уровня · 10% / 3% / 1% с каждой подписки!</b>", ""]
    lines += [
        f"{EMOJI['wallet']} <b>Доступно: {fmt_rich(user.get('ref_balance') or 0.0, ucur)}</b>",
        f"{EMOJI['clock']} <b>На удержании: {fmt_rich(user.get('ref_held') or 0.0, ucur)}</b>",
        "",
    ]
    async def _lvl_stats(lvl: int):
        ids = by_level[lvl]
        if not ids:
            return 0, 0.0
        ph = ",".join("?" * len(ids))
        async def _q1():
            async with connect_db() as db:
                cur = await db.execute(
                    f"SELECT COUNT(*) FROM credits WHERE kind='task' AND status != 'clawed' "
                    f"AND user_id IN ({ph})", ids)
                return (await cur.fetchone())[0] or 0
        async def _q2():
            async with connect_db() as db:
                cur = await db.execute(
                    "SELECT COALESCE(SUM(amount_usd),0) FROM credits "
                    "WHERE user_id=? AND kind='ref' AND level=? AND status != 'clawed'",
                    (uid, lvl))
                return (await cur.fetchone())[0] or 0.0
        return await asyncio.gather(_q1(), _q2())

    lvl_stats = await asyncio.gather(*(_lvl_stats(l) for l in (1, 2, 3)))
    lvl_lines = []
    total_tasks = 0
    for lvl, (tasks_done, earned) in zip((1, 2, 3), lvl_stats):
        ids = by_level[lvl]
        pct = int(REF_PCTS[lvl] * 100)
        total_tasks += tasks_done
        lvl_lines += [
            f"{EMOJI['right']} <b>{lvl_names[lvl]} — {pct}%</b>",
            f"<b>├ Рефералов: <code>{len(ids)}</code></b>",
            f"<b>├ Заданий выполнено: <code>{tasks_done}</code></b>",
            f"<b>└ Заработано: {fmt_rich(earned, ucur)}</b>",
            "",
        ]
    total_refs = sum(len(v) for v in by_level.values())
    head = "<br>".join(lines)
    lvl_items = list(lvl_lines)
    while lvl_items and not lvl_items[-1]:
        lvl_items.pop()
    lvl_html = ("<details><summary>Статистика по уровням</summary>"
                + "<br>".join(lvl_items) + "</details>"
                if lvl_items else "")
    stat_emoji = '<tg-emoji emoji-id="5348583388582292332">📊</tg-emoji>'
    tail = "<br>".join([
        f"{stat_emoji} <b>Статистика</b>",
        f"├ Рефералов: <code>{total_refs}</code>",
        f"├ Выполнено подписок: <code>{total_tasks}</code>",
        f"└ Заработано с них: <b>{fmt_rich(total_earned, ucur)}</b>",
    ])
    link_html = ""
    share_url = ""
    if invite:
        share_url = f"https://t.me/share/url?url={invite.replace(':', '%3A').replace('/', '%2F').replace('?', '%3F').replace('=', '%3D')}"
        link_html = (f"<br>{EMOJI['link']} <b>Твоя реферальная ссылка:</b>"
                     f"<blockquote><b><code>{escape(invite)}</code></b></blockquote>")
    body = f"<b>{head}</b>{link_html}{lvl_html}<br><b>{tail}</b>"
    ref_fid = REF_CARD_FID_STARS if ucur == "stars" else REF_CARD_FID
    img = '<img src="tg://photo?id=refcard"/>\n' if ref_fid else ""
    html = f"{img}<h1>{EMOJI['group']} Реферальная ферма</h1>\n{body}"
    ref_amt = user.get("ref_balance") or 0.0
    ref_lbl = (f"{ref_amt / USD_PER_STAR:.4f} ⭐" if ucur == "stars"
               else f"{ref_amt:.4f}$")
    rows = [[InlineKeyboardButton(text=f"Забрать: {ref_lbl}",
                                  callback_data="ref_transfer",
                                  style="success",
                                  icon_custom_emoji_id="5348445670455943636")]]
    if invite:
        rows.append([InlineKeyboardButton(text="Пригласить друга", url=share_url,
                                          style="primary",
                                          icon_custom_emoji_id="5345929468160549173")])
    rows.append([InlineKeyboardButton(text="Назад", callback_data="back",
                                      icon_custom_emoji_id="5258236805890710909")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    media = ([InputRichMessageMedia(id="refcard", media=InputMediaPhoto(media=ref_fid))]
             if ref_fid else None)
    rich = (InputRichMessage(html=_rh(html), media=media) if media
            else InputRichMessage(html=_rh(html)))
    try:
        await bot.edit_message_text(
            None, chat_id=callback.message.chat.id,
            message_id=callback.message.message_id,
            rich_message=rich, reply_markup=kb)
        _LAST_EDIT.pop(callback.message.message_id, None)
    except Exception as e:
        print(f"ref edit failed: {e}; sending new message")
        plain = _rich_to_plain(html)
        if invite:
            plain += f"\n\nПригласить: {invite}"
        await callback.message.answer(plain, reply_markup=kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "ref_transfer")
async def ref_transfer(callback: CallbackQuery):
    uid = callback.from_user.id
    async with connect_db() as db:
        cur = await db.execute(
            "UPDATE users SET balance = balance + ref_balance, ref_balance = 0 "
            "WHERE user_id = ? AND ref_balance > 0", (uid,))
        await db.commit()
        moved = cur.rowcount > 0
    await callback.answer("Переведено на основной баланс" if moved
                          else "Нечего переводить", show_alert=not moved)
    if moved:
        await ref_screen(callback)


@dp.callback_query(F.data == "profile")
async def profile_screen(callback: CallbackQuery):
    uid = callback.from_user.id
    user = await get_user(uid) or {}
    ucur = user.get("currency") or "usdt"
    balance = _avail(user)
    held = _held(user)
    bal = fmt_compact(balance, ucur)
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM credits WHERE user_id=? AND kind='task' AND status != 'clawed'",
            (uid,))
        subs = (await cur.fetchone())[0] or 0
        cur = await db.execute(
            "SELECT COALESCE(SUM(amount_usd),0) FROM credits "
            "WHERE user_id=? AND status != 'clawed'", (uid,))
        earned = (await cur.fetchone())[0] or 0.0
        _, _, _children = await _ref_graph()
        refs = len(_descendants(_children, uid))
    uav = await _avatar(uid)
    _t0 = _tick("profile.avatar", time.time())
    png = generate_user_card(
        ucur, uav[0], user.get("full_name") or "", user.get("username") or "",
        balance, subs, earned, refs)
    _t0 = _tick("profile.render", _t0)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Вывести: {bal}", callback_data="withdraw", style="success",
            icon_custom_emoji_id="5346214507960120304")],
        [InlineKeyboardButton(text="Назад", callback_data="back",
                              icon_custom_emoji_id="5258236805890710909")],
    ])
    img = '<img src="tg://photo?id=pcard"/>' if png else ""
    user_emoji = EMOJI['user']
    wallet_emoji = EMOJI['wallet']
    clock_emoji = EMOJI['clock']
    html = (
        f'{img}'
        f'<h1>{user_emoji} Профиль</h1>'
        f'<br>'
        f'<b>{wallet_emoji} Доступно для вывода: '
        f'{fmt_compact_rich(balance, ucur)}<br>'
        f'{clock_emoji} На удержании: '
        f'{fmt_compact_rich(held, ucur)}</b>')
    # Edit current message in place (like back_to_card)
    if png:
        await _edit_or_resend(callback, html, kb, png, "pcard")
    else:
        await _edit_or_resend(callback, html, kb)
    _tick("profile.edit", _t0)
    _answer_soon(callback)


_TOP_PERIODS = {"d": 86400, "w": 604800, "m": 2592000, "a": None}


async def _top_data(period: str):
    secs = _TOP_PERIODS.get(period)
    cutoff = int(time.time()) - secs if secs else None
    async with connect_db() as db:
        if cutoff:
            cur = await db.execute(
                "SELECT user_id, COUNT(*) c FROM credits "
                "WHERE kind='task' AND status != 'clawed' AND created_at >= ? "
                "GROUP BY user_id ORDER BY c DESC LIMIT 10", (cutoff,))
        else:
            cur = await db.execute(
                "SELECT user_id, COUNT(*) c FROM credits "
                "WHERE kind='task' AND status != 'clawed' "
                "GROUP BY user_id ORDER BY c DESC LIMIT 10")
        top_tasks = await cur.fetchall()
        _parent, _created, _ = await _ref_graph()
        _counts = _ref_counts(_parent, _created, cutoff)
        top_refs = sorted(_counts.items(), key=lambda kv: -kv[1])[:10]
    ids = {r[0] for r in top_tasks} | {r[0] for r in top_refs}
    names = {}
    if ids:
        ph = ",".join("?" * len(ids))
        async with connect_db() as db:
            cur = await db.execute(
                f"SELECT user_id, full_name, username FROM users WHERE user_id IN ({ph})",
                tuple(ids))
            for iud, fn, un in await cur.fetchall():
                names[iud] = fn or (un if un else str(iud))
    return top_tasks, top_refs, names


async def _section_counts(section: str, period: str) -> dict:
    secs = _TOP_PERIODS.get(period)
    cutoff = int(time.time()) - secs if secs else None
    async with connect_db() as db:
        if section == "refs":
            _parent, _created, _ = await _ref_graph()
            return _ref_counts(_parent, _created, cutoff)
        elif cutoff:
            cur = await db.execute(
                "SELECT user_id, COUNT(*) c FROM credits "
                "WHERE kind='task' AND status != 'clawed' AND created_at >= ? "
                "GROUP BY user_id", (cutoff,))
        else:
            cur = await db.execute(
                "SELECT user_id, COUNT(*) c FROM credits "
                "WHERE kind='task' AND status != 'clawed' GROUP BY user_id")
        return {r[0]: r[1] for r in await cur.fetchall()}


async def _total_users() -> int:
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM users WHERE currency IS NOT NULL")
        return (await cur.fetchone())[0] or 0


async def _top_tpl(section: str, ucur: str):
    key = (section, ucur)
    if key in _TOP_TPL:
        return _TOP_TPL[key]
    
    # Локальное имя файла: top_{section}_{ucur}.jpg
    local_name = f"top_{section}_{ucur}"
    fid = TOP_FID.get(key)
    img = await _load_bg_with_fallback(local_name, fid)
    
    _TOP_TPL[key] = img
    return img


def _fit_line(draw, txt, size, max_w, bold=True, min_size=10):
    txt = (txt or "").strip() or "—"
    font = _font(size, bold)
    while size > min_size and draw.textlength(txt, font=font) > max_w:
        size -= 1
        font = _font(size, bold)
    if draw.textlength(txt, font=font) > max_w:
        while len(txt) > 1 and draw.textlength(txt + "…", font=font) > max_w:
            txt = txt[:-1]
        txt += "…"
    return font, txt


def render_top_card(tpl, place: int, top_pct: float, avatar_raw,
                    full_name: str, username: str, count: int,
                    ucur: str = "usdt") -> bytes | None:
    if tpl is None:
        return None
    img = tpl.copy()
    sx, sy = img.width / _TOP_REF[0], img.height / _TOP_REF[1]
    draw = ImageDraw.Draw(img, "RGBA")
    white = (255, 255, 255, 255)
    sub = (228, 238, 248, 255)

    def _c(txt, cx, cy, size, max_w, bold=True, fill=white):
        font = _fit_font(draw, str(txt), size, max_w, bold)
        bb = draw.textbbox((0, 0), str(txt), font=font)
        draw.text((cx - (bb[2] - bb[0]) / 2,
                   cy - (bb[3] - bb[1]) / 2 - bb[1]),
                  str(txt), font=font, fill=fill)

    def _l(txt, cy, size, max_w, bold, fill):
        font, t = _fit_line(draw, txt, size, max_w * sx, bold)
        bb = draw.textbbox((0, 0), t, font=font)
        draw.text(((430 - 12.6) * sx, cy * sy - (bb[3] - bb[1]) / 2 - bb[1]),
                  t, font=font, fill=fill)

    _c(place, 506.5 * sx, 520.7 * sy, 50, 180 * sx)
    _c(f"{top_pct:.2f}%", 1090.4 * sx, 527.2 * sy, 66, 140 * sx)

    accent = ((86, 224, 128, 255) if ucur == "usdt"
              else (255, 196, 56, 255))
    av_size = int(208 * sx)
    ax = int(252.5 * sx - av_size / 2)
    ay = int(750 * sy - av_size / 2)
    pad = int(av_size * 0.35)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        (ax - pad, ay - pad, ax + av_size + pad, ay + av_size + pad),
        fill=(*accent[:3], 85))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(int(av_size * 0.2))))
    ava = _circle_avatar(avatar_raw, av_size,
                         (full_name or username or "U")[:1], accent)
    img.paste(ava, (ax, ay), ava)
    for d, w, col in ((16, 3, (*accent[:3], 120)), (7, 4, accent)):
        dd, ww = int(d * sx), max(1, int(w * sx))
        draw.ellipse((ax - dd, ay - dd, ax + av_size + dd, ay + av_size + dd),
                     outline=col, width=ww)

    _l(full_name or username or "—",
       717.5, 54, 470, True, white)
    _l(f"@{username}" if username else "—", 792.5, 36, 470, False, sub)
    _c(count, 1376 * sx, 752.7 * sy, 58, 220 * sx)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=85)
    return buf.getvalue()


async def _render_top(callback: CallbackQuery, section: str, period: str = "a"):
    _t0 = time.time()
    uid0 = callback.from_user.id
    (top_tasks, top_refs, names), viewer, counts, (uav, _) = await asyncio.gather(
        _top_data(period), get_user(uid0), _section_counts(section, period),
        _avatar(uid0))
    _tick("top.gather", _t0)

    keycap_ids = ("5244512332385639127", "5244495517588676803",
                  "5242722464894574225", "5242361339749369334",
                  "5244704540762073003", "5242291220113287594",
                  "5242413175709656965", "5242338318724653609",
                  "5244593309699040788")
    zero = '<tg-emoji emoji-id="5242611976860886093">0⃣</tg-emoji>'
    keycap_fb = ["1⃣", "2⃣", "3⃣", "4⃣", "5⃣", "6⃣", "7⃣", "8⃣", "9⃣"]
    place_emoji = [f'<tg-emoji emoji-id="{i}">{keycap_fb[n]}</tg-emoji>'
                   for n, i in enumerate(keycap_ids)]

    def _keycap(place: int) -> str:
        if place <= 9:
            return place_emoji[place - 1]
        return (f'<tg-emoji emoji-id="5244512332385639127">1⃣</tg-emoji>{zero}')

    def _clean(name: str) -> str:
        parts = [w for w in name.split() if not w.startswith("@")]
        return " ".join(parts) or name.lstrip("@")

    def _list(rows):
        out = []
        for i, (iud, c) in enumerate(rows):
            medal = _keycap(i + 1)
            clean_name = escape(_clean(names.get(iud, str(iud))))
            clickable_name = f'<a href="tg://user?id={iud}"><b>{clean_name}</b></a>'
            out.append(f"{medal} {clickable_name} — <b>{c}</b>")
        return out or ["<b>Пока пусто</b>"]

    if section == "refs":
        body = (f"<b>{EMOJI['group']} По рефералам</b><br><br>"
                + "<br>".join(_list(top_refs)))
    else:
        body = (f"<b>{EMOJI['tasks']} По подпискам</b><br><br>"
                + "<br>".join(_list(top_tasks)))
    html = f'<h1>{EMOJI["trophy"]} Топ игроков</h1>{body}'
    period_row = [
        InlineKeyboardButton(text=lbl, callback_data=f"top_{section[0]}_{p}",
                             style="primary" if period == p else None)
        for lbl, p in (("Сутки", "d"), ("Неделя", "w"),
                       ("Месяц", "m"), ("Все время", "a"))
    ]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Подписки", callback_data=f"top_t_{period}",
                              style="primary" if section != "refs" else None,
                              icon_custom_emoji_id="5346207434148980520"),
         InlineKeyboardButton(text="Рефералы", callback_data=f"top_r_{period}",
                              style="primary" if section == "refs" else None,
                              icon_custom_emoji_id="5345899231590789685")],
        period_row,
        [InlineKeyboardButton(text="Назад", callback_data="back",
                              icon_custom_emoji_id="5258236805890710909")]])
    uid = callback.from_user.id
    viewer = viewer or {}
    vucur = viewer.get("currency") or "usdt"
    my_c = counts.get(uid, 0)
    active = {u: c for u, c in counts.items() if c > 0}
    if my_c > 0:
        active.setdefault(uid, my_c)
    # Процент считаем только среди тех, у кого есть хотя бы 1 подписка/реферал
    rank = 1 + sum(1 for c in active.values() if c > my_c)
    pct = rank / max(1, len(active)) * 100
    tpl = await _top_tpl(section, vucur)
    png = (render_top_card(
        tpl, rank, min(pct, 100.0), uav,
        viewer.get("full_name") or "", viewer.get("username") or "", my_c,
        vucur)
        if tpl else None)
    if png:
        await _edit_rich_photo(
            callback, f'<img src="tg://photo?id=topcard"/>{html}',
            png, "topcard", kb, _plain(html))
        _answer_soon(callback)
        return
    try:
        await bot.edit_message_text(
            None, chat_id=callback.message.chat.id,
            message_id=callback.message.message_id,
            rich_message=InputRichMessage(html=_rh(html)), reply_markup=kb)
        _LAST_EDIT.pop(callback.message.message_id, None)
    except Exception:
        await callback.message.answer(_plain(html), reply_markup=kb)
    _answer_soon(callback)


@dp.callback_query(F.data.startswith("top"))
async def top_screen(callback: CallbackQuery):
    parts = callback.data.split("_")
    section = "refs" if len(parts) > 1 and parts[1] == "r" else "tasks"
    period = parts[2] if len(parts) > 2 and parts[2] in _TOP_PERIODS else "a"
    await _render_top(callback, section, period)


@dp.callback_query(F.data == "paid_out")
async def paid_out_stub(callback: CallbackQuery):
    await callback.answer("Статистика выплат в разработке.", show_alert=True)


# ---------- sponsor tasks ----------

_TASK_Q = {}  # uid -> {"items": [...], "pos": int, "seen": set}

_TASK_KIND_ICON = {"channel": "5348262829403188108",
                   "group": "5345899231590789685",
                   "bot": "5348419419615834928",
                   "link": "5345929468160549173"}
_TASK_KIND_VERB = {"channel": "Подписаться", "group": "Вступить",
                   "bot": "Перейти", "link": "Перейти по ссылке"}
_TASK_KIND_TXT = {
    "channel": "Подпишись на канал и нажми «Проверить»",
    "group": "Вступи в группу и нажми «Проверить»",
    "bot": "Перейди в бота и нажми «Проверить»",
    "link": "Перейди по ссылке и нажми «Проверить»",
}
_TASK_NO_NEW = "Новых спонсоров нет — попробуйте позже"
_KIND_CACHE = {}


async def _tg_kind(sp) -> str:
    """Тип чата для публичных t.me-ссылок: chat_id из sponsors -> get_chat."""
    try:
        async with aiosqlite.connect(SP_DB) as db:
            cur = await db.execute(
                "SELECT chat_id FROM sponsors WHERE source=? AND url=? "
                "ORDER BY id DESC LIMIT 1", (sp.source, sp.url))
            row = await cur.fetchone()
        cid = str((row[0] if row else "") or "").strip()
        if not cid:
            return None
        try:
            chat = await bot.get_chat(int(cid))
        except Exception:
            chat = await bot.get_chat(cid if cid.startswith("@") else f"@{cid}")
        t = (getattr(chat, "type", "") or "").lower()
        return "group" if t in ("group", "supergroup") else "channel"
    except Exception as e:
        print(f"tg kind resolve failed {sp.source} {sp.url}: {e}")
        return None


async def _task_kind(sp) -> str:
    t = str((getattr(sp, "meta", None) or {}).get("type") or "").lower()
    t = {"miniapp": "bot", "chat": "group", "supergroup": "group"}.get(t, t)
    if t in ("channel", "group", "bot"):
        return t
    u = (getattr(sp, "url", "") or "").lower()
    if "startapp" in u or "start=" in u:
        return "bot"
    if "t.me/" not in u:
        return "link"
    if sp.url in _KIND_CACHE:
        return _KIND_CACHE[sp.url]
    kind = await _tg_kind(sp)
    if kind is None:
        kind = "group" if ("/+" in u or "joinchat" in u) else "channel"
    _KIND_CACHE[sp.url] = kind
    return kind


async def _credited_task_urls(uid: int) -> set:
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT url FROM credits WHERE user_id=? AND kind='task' "
            "AND status != 'clawed'", (uid,))
        return {r[0] for r in await cur.fetchall()}


_SPONSORS_CACHE = {}
_SPONSORS_TTL = 120


async def _sponsors_for_user(uid: int, chat_id: int):
    ent = _SPONSORS_CACHE.get(uid)
    if ent and time.time() - ent[0] < _SPONSORS_TTL:
        return ent[1]
    try:
        sps = await sponsor_integration.get_sponsors_for_user(
            uid, chat_id, limit=10, surface="tasks")
    except Exception as e:
        print(f"tasks pool failed uid={uid}: {e}")
        sps = ent[1] if ent else []
    _SPONSORS_CACHE[uid] = (time.time(), sps)
    return sps


async def _task_pool(uid: int, chat_id: int) -> list:
    """Пул спонсоров юзера: адаптеры по цене desc + linkni всегда последним. Лимит 10."""
    credited = await _credited_task_urls(uid)
    seen = (_TASK_Q.get(uid) or {}).get("seen") or set()
    items = []
    sps = await _sponsors_for_user(uid, chat_id)
    cands = []
    for sp in sps:
        if sp.url in credited or sp.url in seen:
            continue
        if sp.url in {i["curl"] for i in items} or sp.url in {c.url for c in cands}:
            continue
        cands.append(sp)

    async def _mkitem(sp):
        kind = await _task_kind(sp)
        try:
            price = await _sponsor_price_usd(
                sp.source, sp.url, sp.reward,
                getattr(sp, "ext_id", "") or "", kind)
        except Exception:
            price = 0.0
        return {"source": sp.source, "curl": sp.url, "url": sp.url,
                "ext": getattr(sp, "ext_id", "") or "",
                "title": sp.title or "", "kind": kind,
                "price": price, "share": price * pricing.USER_SHARE}

    items = await asyncio.gather(*(_mkitem(sp) for sp in cands[:10]))
    items = [i for i in items if i]
    items.sort(key=lambda i: -i["price"])
    # linkni всегда в хвосте, даже если пул пуст или linkni уже был
    try:
        ln = _linkni.links_for_bot("tasks")
        if ln:
            price = await pricing.price_usd("linkni", 0.0)
            items.append({"source": "linkni", "curl": "linkni://tasks_1", "url": ln[0],
                          "title": "Linkni", "kind": "bot",
                          "price": price, "share": price * pricing.USER_SHARE})
    except Exception as e:
        print(f"linkni pool failed: {e}")
    return items


async def _task_state(uid: int, chat_id: int):
    """Очередь заданий юзера: уже выданные задания не пропадают, новые дополняются в хвост."""
    st = _TASK_Q.get(uid)
    if st is None:
        st = _TASK_Q[uid] = {"items": [], "pos": 0, "seen": set()}
    have = {i["curl"] for i in st["items"]}
    for i in await _task_pool(uid, chat_id):
        if i["curl"] in have:
            continue
        st["items"].append(i)
        if i["source"] != "linkni":
            st["seen"].add(i["curl"])
    return st


async def _task_edit(callback: CallbackQuery, text: str, kb):
    try:
        await bot.edit_message_text(
            None, chat_id=callback.message.chat.id,
            message_id=callback.message.message_id,
            rich_message=InputRichMessage(html=_rh(text)), reply_markup=kb)
        _LAST_EDIT.pop(callback.message.message_id, None)
    except Exception as e:
        if "message is not modified" in str(e):
            return
        # обычный HTML не понимает <br> — обычным сообщением шлём простой текст
        await callback.message.answer(_plain(text), reply_markup=kb)


async def _render_task(callback: CallbackQuery, uid: int, chat_id: int):
    _t0 = time.time()
    user = await get_user(uid) or {}
    ucur = user.get("currency") or "usdt"
    st = await _task_state(uid, chat_id)
    _t0 = _tick("tasks.pool", _t0)
    # Ensure queue is not empty (linkni should always be present)
    if not st["items"] or st["pos"] >= len(st["items"]):
        # Force refresh pool
        _TASK_Q[uid] = {"items": [], "pos": 0, "seen": set()}
        st = await _task_state(uid, chat_id)
        if not st["items"]:
            text = "<b>Заданий сейчас нет</b>"
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Назад", callback_data="back",
                                      icon_custom_emoji_id="5258236805890710909")],
            ])
            await _task_edit(callback, text, kb)
            return
    it = st["items"][st["pos"]]
    kind = it["kind"]
    total = len(st["items"]) - st["pos"]
    reward = fmt_compact(it["share"], ucur)
    text = (f"<b>{EMOJI['rocket']} {_TASK_KIND_TXT[kind]}</b><br><br>"
            f"<b>{EMOJI['briefcase']} Всего заданий — {total}</b>")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{_TASK_KIND_VERB[kind]} • {reward}", url=it["url"],
            style="success", icon_custom_emoji_id=_TASK_KIND_ICON[kind])],
        [InlineKeyboardButton(text="Проверить", callback_data="t_check",
                              style="primary",
                              icon_custom_emoji_id="5348235921433080508"),
         InlineKeyboardButton(text="Пропустить", callback_data="t_skip",
                              style="danger",
                              icon_custom_emoji_id="5346231249742639365")],
        [InlineKeyboardButton(text="Назад", callback_data="back",
                              icon_custom_emoji_id="5258236805890710909")],
    ])
    await _task_edit(callback, text, kb)
    _tick("tasks.edit", _t0)


@dp.callback_query(F.data == "tasks")
async def tasks_screen(callback: CallbackQuery):
    await callback.answer("Ищу задания...")
    uid = callback.from_user.id
    _TASK_Q[uid] = {"items": [], "pos": 0, "seen": set()}
    await _render_task(callback, uid, callback.message.chat.id)


@dp.callback_query(F.data == "t_skip")
async def task_skip(callback: CallbackQuery):
    uid = callback.from_user.id
    chat_id = callback.message.chat.id
    st = _TASK_Q.get(uid)
    if not st or st["pos"] >= len(st["items"]):
        st = await _task_state(uid, chat_id)
        if not st or st["pos"] >= len(st["items"]):
            await callback.answer(_TASK_NO_NEW)
            return
    # Пропускаем только текущее задание, остальная очередь на месте
    st["pos"] += 1
    await _render_task(callback, uid, chat_id)
    _answer_soon(callback)


@dp.callback_query(F.data == "t_check")
async def task_check(callback: CallbackQuery):
    uid = callback.from_user.id
    chat_id = callback.message.chat.id
    st = _TASK_Q.get(uid)
    if not st or st["pos"] >= len(st["items"]):
        st = await _task_state(uid, chat_id)
        if not st or st["pos"] >= len(st["items"]):
            await callback.answer("Нет активного задания")
            return
    it = st["items"][st["pos"]]
    ok = False
    if it["source"] == "linkni":
        try:
            credited = await _credited_task_urls(uid)
            for e in await _linkni.billable_events(uid, "tasks"):
                sc = str(e.get("sub_code") or "")
                if not (sc == "tasks_1" or sc.startswith("tasks_")):
                    continue
                curl_e = f"linkni://{sc}/{_linkni.event_key(e)}"
                if curl_e in credited:
                    continue
                await _credit_sub(uid, "linkni", curl_e, 0.0)
                credited.add(curl_e)
                ok = True
                try:
                    from sponsors_core import db as sdb
                    from sponsors_core.models import SubscriptionEvent
                    await sdb.record_event(SubscriptionEvent(
                        source="linkni", user_id=uid, action="subscribed",
                        url=curl_e, bot_name="tasks", raw={"sub_code": sc}))
                except Exception:
                    pass
        except Exception as e:
            print(f"linkni check failed uid={uid}: {e}")
    else:
        try:
            # Проверяет только адаптер-источник: чужие адаптеры не могут
            # перетереть статус той же ссылки на unsubscribed
            if it["source"] not in _ADAPTERS:
                cfg = {"bot_name": "tasks"}
                if PROXY_URL:
                    cfg["proxy"] = PROXY_URL
                _ADAPTERS[it["source"]] = get_adapter(it["source"], cfg)
            ad = _ADAPTERS.get(it["source"])
            statuses = (await ad.check_subscriptions(uid, [it["curl"]])
                        if ad and hasattr(ad, "check_subscriptions") else {})
            if statuses.get(it["curl"]) == "subscribed":
                await _credit_sub(uid, it["source"], it["curl"], 0.0,
                                  ext_id=it.get("ext", ""))
                await sponsor_integration._record_checked_subscriptions(
                    uid, {it["curl"]: "subscribed"})
                ok = True
        except Exception as e:
            print(f"task check failed uid={uid} url={it['curl']}: {e}")
    if ok:
        user = await get_user(uid) or {}
        ucur = user.get("currency") or "usdt"
        try:
            share = await _share_usd(it["source"], it["curl"], 0.0,
                                     ext_id=it.get("ext", ""))
        except Exception:
            share = 0.0
        await callback.answer(f"Начислено {fmt_compact(share, ucur)}")
        # Задание выполнено — очередь сдвигается на одно, новые задания подтянутся в хвост
        st["pos"] += 1
        await _render_task(callback, uid, chat_id)
    else:
        await callback.answer("Подписка пока не подтверждена — попробуйте снова")


@dp.callback_query(F.data == "piggy")
async def piggy_screen(callback: CallbackQuery):
    await _render_piggy(callback)


@dp.callback_query(F.data == "piggy_w")
async def piggy_winners(callback: CallbackQuery):
    await _render_piggy_winners(callback, 0)


@dp.callback_query(F.data == "piggy_wn_info")
async def piggy_wn_info(callback: CallbackQuery):
    _answer_soon(callback)


@dp.callback_query(F.data.startswith("piggy_wn_"))
async def piggy_wn_nav(callback: CallbackQuery):
    try:
        idx = int(callback.data.rsplit("_", 1)[-1])
    except ValueError:
        idx = 0
    await _render_piggy_winners(callback, idx)


@dp.callback_query(F.data == "t_close")
async def task_close(callback: CallbackQuery):
    uid = callback.from_user.id
    _TASK_Q.pop(uid, None)
    try:
        await callback.message.delete()
    except Exception:
        pass
    user = await get_user(uid)
    if user:
        await send_main_card(callback.message.chat.id, user)
    _answer_soon(callback)


# ---------- withdraw ----------

_WD_SCREEN_TPL = {}
_WD_LOGO_TPL = {"stars": ASSETS_DIR / "wd_logo_stars.png",
                "usdt": ASSETS_DIR / "wd_logo_usdt.png"}
# координаты в пространстве исходника 1280x679, anchor="ls"
_WD_REF = (1280, 679)

# ---------- withdraw card templates (1670x942) ----------
_WD_CARD_TPL = {
    "cryptobot": "AgACAgIAAxkBAAICgGsaeXLNiMRj7nqCoeoMyBSMt_guAAIjHmsbMAPQSCt5Ev9GsUriAQADAgADeQADPQQ",
    "xrocket": "AgACAgIAAxkBAAICM2saYtYD_vXjEkks2zsK-8E7jIsfAAKeHWsbMAPQSAoHeonrLVawAQADAgADeQADPQQ",
    "stars": "AgACAgIAAxkBAAICN2saY6tRDl4mZoqzBbX4R5XdOtibAAKiHWsbMAPQSCx7PGUHVqlTAQADAgADeQADPQQ",
    "gifts": "AgACAgIAAxkBAAIClWsafBm12bktLC6MxRmlAThZNmJ1AAJMHmsbMAPQSNbs3Tm7bjRqAQADAgADeQADPQQ",
}
for _pk in ("stars", "cryptobot", "xrocket", "gifts"):
    WD_PAYOUT_FID[_pk] = WD_PAYOUT_FID.get(_pk) or _WD_CARD_TPL[_pk]
_WD_CARD_REF = (1670, 942)
_WD_CARD_POS = {
    "amount": (340, 175, 565, 115),
    "time": (335, 505, 570, 85),
    "user_avatar": (105, 650, 185, 185),
    "user_name": (395, 680, 525, 65),
    "user_username": (395, 755, 525, 65),
    "bot_avatar": (1080, 700, 105, 105),
    "bot_name": (1270, 690, 320, 60),
    "bot_username": (1270, 755, 320, 60),
}
_WD_CARD_AVATAR_ACCENT = {
    "usdt": (52, 211, 153, 255),   # green
    "stars": (255, 181, 46, 255),  # gold
}
_WD_CARD_TPL_CACHE = {}
_WD_LABEL_POS = {"balance": (108, 153, "На балансе —"),
                 "hold": (108, 223, "На удержании —"),
                 "withdrawn": (108, 529, "Выведено —")}
_WD_COLOR = (238, 236, 250)
_WD_LABEL_FONT = 32
_WD_DX = {"balance": 9, "hold": 8, "withdrawn": -9}
_WD_DY = {"withdrawn": -1}
_WD_LOGO = {}
wd_pending = {}


class WDStates(StatesGroup):
    amount_stars = State()
    amount_usdt = State()
    admin_link = State()


def _wd_logo(ucur: str):
    if ucur not in _WD_LOGO:
        p = _WD_LOGO_TPL.get(ucur)
        try:
            _WD_LOGO[ucur] = Image.open(p).convert("RGBA") if p and p.exists() else None
        except Exception:
            _WD_LOGO[ucur] = None
    return _WD_LOGO[ucur]


async def _wd_card_tpl(key: str):
    if key in _WD_CARD_TPL_CACHE:
        return _WD_CARD_TPL_CACHE[key]
    fid = _WD_CARD_TPL.get(key)
    if not fid:
        return None
    
    # Локальное имя: wd_{key}.jpg
    local_name = f"wd_{key}"
    img = await _load_bg_with_fallback(local_name, fid)
    
    _WD_CARD_TPL_CACHE[key] = img
    return img


def _circle_avatar_with_ring(raw, size: int, accent_color):
    """Круглый аватар с обводкой как в главном меню (свечение + 2 кольца)."""
    if raw:
        try:
            im = Image.open(io.BytesIO(raw)).convert("RGBA").resize((size, size))
        except Exception:
            raw = None
    if not raw:
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((0, 0, size - 1, size - 1), fill=accent_color)
        f = _font(int(size * 0.45))
        t = "U"
        bb = d.textbbox((0, 0), t, font=f)
        d.text(((size - (bb[2] - bb[0])) / 2, (size - (bb[3] - bb[1])) / 2 - bb[1]), t,
               font=f, fill=(255, 255, 255, 255))
    # Маска
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    # Кольца (как в draw_user_header)
    pad = max(16, 7) + 3  # 16+3=19, но делаем 10
    ring = Image.new("RGBA", (size + pad * 2, size + pad * 2), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    for d, w, col in ((16, 3, (*accent_color[:3], 120)), (7, 4, accent_color)):
        rd.ellipse((pad - d - w, pad - d - w,
                    size + pad + d, size + pad + d),
                   outline=col, width=w)
    # Наклеить аватар в центр кольца
    ring.paste(out, (pad, pad), out)
    return ring, pad


async def render_withdraw_card(ucur: str, tpl_key: str,
                               amount_usd: float, time_str: str,
                               user_avatar_raw, user_full_name: str, user_username: str,
                               bot_avatar_raw, bot_name: str, bot_username: str) -> bytes | None:
    """Рендер карточки вывода 1670x942."""
    tpl = await _wd_card_tpl(tpl_key)
    if tpl is None:
        return None
    img = tpl.copy()
    sx, sy = img.width / _WD_CARD_REF[0], img.height / _WD_CARD_REF[1]
    draw = ImageDraw.Draw(img, "RGBA")

    accent = _WD_CARD_AVATAR_ACCENT.get(ucur, (255, 255, 255, 255))

    is_usdt = ucur == "usdt"
    is_stars = ucur == "stars"
    is_gifts = tpl_key == "gifts"
    is_star_pay = is_stars or is_gifts

    # 1. Сумма выплаты (слева)
    if is_usdt:
        amt_val = _floor_usd(amount_usd)
        amount_num = f"{amt_val:.2f}"
        amount_txt = f"{amt_val:.2f} USDT"
    else:
        amt_val = int(_floor_stars(amount_usd / USD_PER_STAR))
        amount_num = f"{amt_val}"
        amount_txt = f"{amt_val}"
    ax, ay, aw, ah = _WD_CARD_POS["amount"]
    ay += 82
    if is_usdt:
        ay -= 4
        ax -= 1
    # Все 4 формата: сумма на 30% меньше, выше на 3 пикселя, правее на 8 пикселей
    ay += 13 - 3  # было +13, теперь +10 (выше на 3)
    ax += 8  # правее на 8px
    # USDT: базовый 100pt * 0.7 = 70pt; stars/gifts: 95pt * 0.7 = 66.5pt
    base_font_size = int(100 * 0.7) if is_usdt else int(95 * 0.7)
    font = _fit_font(draw, amount_txt, base_font_size, aw * sx)
    
    # Рисуем сумму белую
    draw.text((ax * sx, ay * sy), amount_num, font=font, fill=(255, 255, 255, 255), anchor="ls")
    
    # Для USDT: слово USDT такого же размера зеленым справа от числа с увеличенным gap
    if is_usdt:
        usdt_font = font  # тот же размер
        bb_num = draw.textbbox((ax * sx, ay * sy), amount_num, font=font, anchor="ls")
        draw.text((bb_num[2] + int(10 * sx), ay * sy), "USDT", font=usdt_font, fill=(30, 180, 130, 255), anchor="ls")
    else:
        # Для stars/gifts: иконка звезды справа от суммы, на 15% больше
        ic = _stars_icon()
        if ic is not None:
            bb = draw.textbbox((ax * sx, ay * sy), amount_num, font=font, anchor="ls")
            isz = int(70 * sy * 1.15)  # было 70, увеличиваем на 15%
            ix = bb[2] + int(10 * sx)
            iy = (bb[1] + bb[3]) // 2 - isz // 2
            _paste_icon(img, ic, ix, iy, isz)

    # 2. Время выплаты (по центру) — формат DD.MM.YY HH:MM по МСК, левее 6px, ниже 3px, меньше шрифт, серый
    try:
        from datetime import datetime, timezone, timedelta
        dt = datetime.strptime(time_str, "%d.%m.%Y %H:%M")
        dt_msk = dt.replace(tzinfo=timezone.utc) + timedelta(hours=3)
        time_str_short = dt_msk.strftime("%d.%m.%y %H:%M") + " по МСК"
    except Exception:
        time_str_short = time_str
    tx, ty, tw, th = _WD_CARD_POS["time"]
    tx -= 6  # 6px левее
    ty += 1   # было -1, теперь +2px ниже
    # Для cryptobot: +3px НИЖЕ
    # Для xrocket: +3px НИЖЕ + еще 3px ниже (итого +6)
    # Для stars/gifts: -1px вверх
    if tpl_key == "cryptobot":
        ty += 3
    elif tpl_key == "xrocket":
        ty += 6
    else:
        ty -= 1
    font = _fit_font(draw, time_str_short, 48, tw * sx)
    bb = draw.textbbox((0, 0), time_str_short, font=font)
    cx = (tx + tw / 2) * sx
    cy = (ty + th / 2) * sy
    draw.text((cx - (bb[2] - bb[0]) / 2, cy - (bb[3] - bb[1]) / 2 - bb[1]),
              time_str_short, font=font, fill=(200, 200, 200, 255))  # серый

    # 3. Аватарка пользователя — только свечение, без колец, 5px правее, 15px ниже
    uax, uay, uav_size, _ = _WD_CARD_POS["user_avatar"]
    av_size = int(uav_size * min(sx, sy))
    uax += 5  # 5px правее
    uay += 15  # 15px ниже
    # Свечение
    glow_pad = int(av_size * 0.4)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        (int((uax - glow_pad) * sx), int((uay - glow_pad) * sy),
         int((uax + av_size + glow_pad) * sx), int((uay + av_size + glow_pad) * sy)),
        fill=(*accent[:3], 85))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(int(av_size * 0.22))))
    # Аватар
    letter = (user_full_name or user_username or "U")[:1]
    ava = _circle_avatar(user_avatar_raw, av_size, letter, accent)
    img.paste(ava, (int(uax * sx), int(uay * sy)), ava)
    # КОЛЬЦА УБРАНЫ

    # 4. Имя пользователя
    ux, uy, uw, uh = _WD_CARD_POS["user_name"]
    uy += 53
    clean_name = _clean_name(user_full_name)
    # Для stars: font -2pt (58), ниже на 2px
    if is_stars:
        name_font_size = 58
        uy_adj = 2
    else:
        name_font_size = 60
        uy_adj = 0
    font = _fit_font(draw, clean_name, name_font_size, uw * sx)
    draw.text((ux * sx, (uy + uy_adj) * sy), clean_name, font=font, fill=(255, 255, 255, 255), anchor="ls")

    # 5. Юзернейм пользователя — 53px ниже
    ux2, uy2, uw2, uh2 = _WD_CARD_POS["user_username"]
    uy2 += 53
    font = _fit_font(draw, f"@{user_username}" if user_username else "—", 50, uw2 * sx, bold=False)
    draw.text((ux2 * sx, uy2 * sy), f"@{user_username}" if user_username else "—",
              font=font, fill=(255, 255, 255, 255), anchor="ls")

    # 6. Аватарка бота — только свечение, без колец, левее 12px, выше 21px, чуть меньше юзера
    bax, bay, _, _ = _WD_CARD_POS["bot_avatar"]
    bav_size_px = int(av_size * 0.92)  # чуть меньше
    bax -= 12  # 12px левее
    bay -= 21  # 21px выше
    # Свечение
    glow_pad = int(bav_size_px * 0.4)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        (int((bax - glow_pad) * sx), int((bay - glow_pad) * sy),
         int((bax + bav_size_px + glow_pad) * sx), int((bay + bav_size_px + glow_pad) * sy)),
        fill=(*accent[:3], 85))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(int(bav_size_px * 0.22))))
    # Аватар
    letter = (bot_name or bot_username or "B")[:1]
    ava = _circle_avatar(bot_avatar_raw, bav_size_px, letter, accent)
    img.paste(ava, (int(bax * sx), int(bay * sy)), ava)
    # КОЛЬЦА УБРАНЫ

    # 7. Имя бота — 53px ниже
    bx, by, bw, bh = _WD_CARD_POS["bot_name"]
    by += 53
    # Для всех: +3px вверх, +5pt больше (60->65)
    by -= 3
    clean_bot_name = _clean_name(bot_name)
    font = _fit_font(draw, clean_bot_name, 65, bw * sx)
    draw.text((bx * sx, by * sy), clean_bot_name, font=font, fill=(255, 255, 255, 255), anchor="ls")

    # 8. Юзернейм бота — 53px ниже
    bx2, by2, bw2, bh2 = _WD_CARD_POS["bot_username"]
    by2 += 53
    # Для всех: -5pt меньше (35->30)
    font = _fit_font(draw, f"@{bot_username}" if bot_username else "—", 30, bw2 * sx, bold=False)
    draw.text((bx2 * sx, by2 * sy), f"@{bot_username}" if bot_username else "—",
              font=font, fill=(255, 255, 255, 255), anchor="ls")

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=88)
    return buf.getvalue()


async def _wd_screen_tpl(ucur: str):
    """Шаблон экрана вывода: wd_screen_{ucur}.jpg, затем wd_{ucur}.jpg, или file_id."""
    if ucur in _WD_SCREEN_TPL:
        return _WD_SCREEN_TPL[ucur]
    fid = WD_SCREEN_FID.get(ucur, "")
    img = None
    for name in (f"wd_screen_{ucur}", f"wd_{ucur}"):
        if (ASSETS_DIR / f"{name}.jpg").exists() or fid:
            img = await _load_bg_with_fallback(name, fid)
            break
    _WD_SCREEN_TPL[ucur] = img
    return img


async def render_wd_bg(ucur: str, balance_usd: float, hold_usd: float, withdrawn_usd: float) -> bytes | None:
    tpl = await _wd_screen_tpl(ucur)
    if tpl is None:
        return None
    img = tpl.convert("RGB")
    sx, sy = img.width / _WD_REF[0], img.height / _WD_REF[1]
    draw = ImageDraw.Draw(img)
    vals = {"balance": balance_usd, "hold": hold_usd, "withdrawn": withdrawn_usd}
    logo = _wd_logo(ucur) if ucur == "usdt" else None
    icon_size = int(32 * min(sx, sy))
    for key, (lx, ly, label) in _WD_LABEL_POS.items():
        v = vals[key] / USD_PER_STAR if ucur == "stars" else vals[key]
        if ucur == "stars":
            v = _floor_stars(v)
        else:
            v = _floor_usd(v)
        txt = f"{v:.2f}"
        lpx, lpy = int(lx * sx), int(ly * sy)
        lfont = _font(_WD_LABEL_FONT)
        lb = draw.textbbox((lpx, lpy), label, font=lfont, anchor="ls")
        px = lb[2] + int((14 + _WD_DX.get(key, 0)) * sx)
        py = int((ly + _WD_DY.get(key, 0)) * sy)
        size = 35
        font = _font(size)
        while size > 16 and draw.textlength(txt, font=font) > img.width - px - int(80 * sx):
            size -= 1
            font = _font(size)
        bbox = draw.textbbox((px, py), txt, font=font, anchor="ls")
        draw.text((px, py), txt, font=font, fill=_WD_COLOR, anchor="ls")
        if ucur == "stars":
            ic = _stars_icon()
            if ic is not None:
                isz = int(44 * min(sx, sy))
                _paste_icon(img, ic, bbox[2] + int(14 * sx),
                            (bbox[1] + bbox[3]) // 2 - isz // 2, isz)
        elif logo is not None:
            icon = logo.resize((icon_size, icon_size), Image.LANCZOS)
            ix = bbox[2] + int(10 * sx)
            icy = (bbox[1] + bbox[3]) // 2 - icon_size // 2
            img.paste(icon, (ix, icy), icon)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


# Подарки для stars: (emoji_id, price_stars) — 12 подарков в правильном порядке
# Ряд 1: 🧸 💝 🎁 🎁(новый)  -> 0, 1, 2, 10
# Ряд 2: 🎂 🌹 💐 🍾        -> 3, 4, 5, 11
# Ряд 3: 🚀 🏆 💍 💎        -> 6, 7, 8, 9
_GIFTS = [
    ("5280598054901145762", 15),   # 0 🧸
    ("5283228279988309088", 50),   # 1 💝 (heart)
    ("5280615440928758599", 15),   # 2 🎁
    ("5280659198055572187", 25),   # 3 🎂
    ("5280947338821524402", 25),   # 4 🌹
    ("5280774333243873175", 50),   # 5 💐
    ("5283080528818360566", 50),   # 6 🚀
    ("5280769763398671636", 50),   # 7 🏆
    ("5280651583078556009", 100),  # 8 💍
    ("5280922999241859582", 100),  # 9 💎
    ("5379850840691476775", 15),   # 10 🎁 (новый gift)
    ("5370900768796711127", 25),   # 11 🍾 (bottle)
]

# Маппинг для правильного порядка в UI (как в wd_gifts)
_GIFT_UI_ORDER = [0, 1, 2, 10, 3, 4, 5, 11, 6, 7, 8, 9]


def _wd_method_kb(ucur: str) -> InlineKeyboardMarkup:
    if ucur == "stars":
        rows = [[
            InlineKeyboardButton(text="Звёзды", callback_data="wd_stars",
                                 icon_custom_emoji_id="5348221138155644425"),
            InlineKeyboardButton(text="Подарки", callback_data="wd_gifts",
                                 icon_custom_emoji_id="5345916304085790027"),
        ]]
    else:
        rows = [[
            InlineKeyboardButton(text="CryptoBot", callback_data="wd_cryptobot",
                                 icon_custom_emoji_id="5406612507034948020"),
            InlineKeyboardButton(text="xRocket", callback_data="wd_xrocket",
                                 icon_custom_emoji_id="5415897719522744378"),
        ]]
    rows.append([InlineKeyboardButton(text="Назад", callback_data="back",
                                      icon_custom_emoji_id="5258236805890710909")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def send_wd_screen(callback: CallbackQuery, do_answer: bool = True):
    _t0 = time.time()
    uid = callback.from_user.id
    user = await get_user(uid) or {}
    ucur = user.get("currency") or "usdt"
    balance, hold = _avail(user), _held(user)
    withdrawn = await user_paid_usd(uid)
    png = await render_wd_bg(ucur, balance, hold, withdrawn)
    _tick("wd.render", _t0)
    kb = _wd_method_kb(ucur)
    chat_id = callback.message.chat.id
    await _del_main(chat_id, uid)
    if not png:
        text = (f"<b>{EMOJI['card']} Вывод средств</b>\n\n"
                f"<b>{EMOJI['info'] if 'info' in EMOJI else EMOJI['bulb']} Выберите способ вывода:</b>")
        try:
            sent = await bot.send_rich_message(
                chat_id, InputRichMessage(html=_rh(text)), reply_markup=kb)
        except Exception:
            sent = await bot.send_message(chat_id, _plain(text), reply_markup=kb)
        await _set_main(uid, sent.message_id)
        if do_answer:
            _answer_soon(callback)
        return
    html = (
        '<img src="tg://photo?id=wd"/>\n'
        f'<h1>{EMOJI["card"]} Вывод средств</h1>\n'
        f'<b>{EMOJI["bulb"]} Выберите способ вывода:</b>'
    )
    try:
        sent = await _send_rich_photo(chat_id, html, png, "wd.png", "wd", kb)
    except Exception:
        text = (f"<b>{EMOJI['card']} Вывод средств</b>\n\n"
                f"<b>{EMOJI['bulb']} Выберите способ вывода:</b>")
        try:
            sent = await bot.send_rich_message(
                chat_id, InputRichMessage(html=_rh(text)), reply_markup=kb)
        except Exception:
            sent = await bot.send_message(chat_id, _plain(text), reply_markup=kb)
    await _set_main(uid, sent.message_id)
    if do_answer:
        _answer_soon(callback)


@dp.callback_query(F.data == "withdraw")
async def withdraw_start(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await send_wd_screen(callback)


@dp.callback_query(F.data.in_({"wd_stars", "wd_cryptobot", "wd_xrocket"}))
async def wd_method(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    user = await get_user(uid) or {}
    ucur = user.get("currency") or "usdt"
    method = callback.data[3:]
    need = "stars" if method == "stars" else "usdt"
    if ucur != need:
        label = "Звёзды" if need == "stars" else "USDT"
        await callback.answer(f"Смените валюту на {label} в настройках (Помощь → Валюта)", show_alert=True)
        return
    if method == "stars" and not callback.from_user.username:
        await callback.answer("Для вывода звёзд установите username в профиле", show_alert=True)
        return
    balance, hold = _avail(user), _held(user)
    chat_id = callback.message.chat.id
    await _del_main(chat_id, uid)
    if method == "stars":
        sent = await callback.message.answer(
            f"<b>{EMOJI['star']} Вывод звёзд\n\n"
            f"{EMOJI['gift']}<i> Вывод через fragment.com по username</i>\n\n"
            f"Введите сумму вывода (звёзды):\n"
            f"<blockquote>{EMOJI['warn']} Мин: {MIN_WD_STARS} {E_STAR} Макс: {MAX_WD_STARS:,} {E_STAR}</blockquote>\n\n"
            f"{EMOJI['wallet']} Доступно: {fmt_rich(balance, ucur)}\n"
            f"{EMOJI['clock']} На удержании: {fmt_rich(hold, ucur)}</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Назад", callback_data="withdraw",
                                     icon_custom_emoji_id="5258236805890710909")]]))
        await state.update_data(wd_menu_msg=sent.message_id)
        await state.set_state(WDStates.amount_stars)
    else:
        m_name = "xRocket" if method == "xrocket" else "CryptoBot"
        sent = await callback.message.answer(
            f"<b>{EMOJI['card']} Вывод — {m_name}\n\n"
            f"Введите сумму вывода в USDT:\n"
            f"<blockquote>{EMOJI['warn']} Мин: ${MIN_WD_USD} Макс: ${MAX_WD_USD}</blockquote>\n\n"
            f"{EMOJI['wallet']} Доступно: {fmt_rich(balance, ucur)}\n"
            f"{EMOJI['clock']} На удержании: {fmt_rich(hold, ucur)}</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Назад", callback_data="withdraw",
                                     icon_custom_emoji_id="5258236805890710909")]]))
        await state.update_data(wd_menu_msg=sent.message_id, wd_method=method)
        await state.set_state(WDStates.amount_usdt)
    await _set_main(uid, sent.message_id)
    _answer_soon(callback)


@dp.callback_query(F.data == "wd_gifts")
async def wd_gifts(callback: CallbackQuery, state: FSMContext):
    """Экран выбора подарков для вывода Stars."""
    await state.clear()
    uid = callback.from_user.id
    user = await get_user(uid) or {}
    balance = _avail(user)
    balance_stars = int(balance / USD_PER_STAR)

    chat_id = callback.message.chat.id
    await _del_main(chat_id, uid)

    # 12 подарков, по 4 в ряд (используем _GIFT_UI_ORDER для правильного порядка)
    rows = []
    for row_start in range(0, 12, 4):
        row = []
        for ui_idx in _GIFT_UI_ORDER[row_start:row_start + 4]:
            emoji_id, price = _GIFTS[ui_idx]
            row.append(InlineKeyboardButton(text=" ", callback_data=f"gift_select_{ui_idx}", icon_custom_emoji_id=emoji_id))
        rows.append(row)

    # Ряд 4: Назад
    rows.append([
        InlineKeyboardButton(text="Назад", callback_data="withdraw",
                             icon_custom_emoji_id="5258236805890710909"),
    ])

    kb = InlineKeyboardMarkup(inline_keyboard=rows)

    text = (f"<b>{EMOJI['gift']} Выберите подарок\n\n"
            f"{EMOJI['wallet']} Баланс: {balance_stars} {E_STAR}</b>")

    sent = await callback.message.answer(text, parse_mode="HTML", reply_markup=kb)
    await _set_main(uid, sent.message_id)
    _answer_soon(callback)


@dp.callback_query(F.data.in_({"heart", "gift", "bottle"}))
async def gift_extra(callback: CallbackQuery, state: FSMContext):
    """Обработка нажатий на heart/gift/bottle - показываем цену и кнопку покупки."""
    await state.clear()
    uid = callback.from_user.id
    user = await get_user(uid) or {}
    balance = _avail(user)
    balance_stars = int(balance / USD_PER_STAR)

    # Цены для специальных эмодзи
    prices = {
        "heart": 50,   # 💝 (idx 1)
        "gift": 15,    # 🎁 (idx 2)
        "bottle": 25,  # 🍾 (idx 11)
    }
    price = prices[callback.data]
    subtype_idx = {"heart": 1, "gift": 2, "bottle": 11}
    idx = subtype_idx[callback.data]
    emoji_id = _GIFTS[idx][0]

    # Строим клавиатуру в правильном порядке (_GIFT_UI_ORDER)
    rows = []
    for row_start in range(0, 12, 4):
        row = []
        for ui_idx in _GIFT_UI_ORDER[row_start:row_start + 4]:
            emoji_id_f, _ = _GIFTS[ui_idx]
            style = "primary" if ui_idx == idx else None
            row.append(InlineKeyboardButton(text=" ", callback_data=f"gift_select_{ui_idx}", icon_custom_emoji_id=emoji_id_f, style=style))
        rows.append(row)

    # Ряд 4: Приобрести подарок (текстовая кнопка, без icon_custom_emoji_id)
    rows.append([
        InlineKeyboardButton(text=f"Приобрести подарок • {price} ⭐", callback_data=f"gift_buy_select_{idx}_{price}", style="success"),
    ])
    # Ряд 5: Назад
    rows.append([
        InlineKeyboardButton(text="Назад", callback_data="wd_gifts"),
    ])

    kb = InlineKeyboardMarkup(inline_keyboard=rows)

    # Эмодзи для отображения выбранного подарка
    gift_emoji_map = {1: "💝", 2: "🎁", 11: "🍾"}
    text = (f"<b>{gift_emoji_map.get(idx, '🎁')} Выбран подарок</b>\n\n"
            f"<b>{price} {E_STAR}</b>\n\n"
            f"{EMOJI['wallet']} Баланс: {balance_stars} {E_STAR}")

    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    except Exception:
        await callback.message.answer(text, parse_mode="HTML", reply_markup=kb)
    _answer_soon(callback)


@dp.callback_query(F.data.startswith("gift_select_"))
async def gift_select(callback: CallbackQuery, state: FSMContext):
    """Обработка нажатий на обычные подарки."""
    await state.clear()
    uid = callback.from_user.id
    user = await get_user(uid) or {}
    balance = _avail(user)
    balance_stars = int(balance / USD_PER_STAR)

    idx = int(callback.data.split("_")[2])
    emoji_id, price = _GIFTS[idx]

    # Строим клавиатуру в правильном порядке (_GIFT_UI_ORDER)
    rows = []
    for row_start in range(0, 12, 4):
        row = []
        for ui_idx in _GIFT_UI_ORDER[row_start:row_start + 4]:
            emoji_id_f, _ = _GIFTS[ui_idx]
            style = "primary" if ui_idx == idx else None
            row.append(InlineKeyboardButton(text=" ", callback_data=f"gift_select_{ui_idx}", icon_custom_emoji_id=emoji_id_f, style=style))
        rows.append(row)

    # Ряд 4: Приобрести подарок (текстовая кнопка, без icon_custom_emoji_id)
    rows.append([
        InlineKeyboardButton(text=f"Приобрести подарок • {price} ⭐", callback_data=f"gift_buy_select_{idx}_{price}", style="success"),
    ])
    # Ряд 5: Назад
    rows.append([
        InlineKeyboardButton(text="Назад", callback_data="wd_gifts"),
    ])

    kb = InlineKeyboardMarkup(inline_keyboard=rows)

    emoji_fb = ["🧸", "💝", "🎁", "🎂", "🌹", "💐", "🚀", "🏆", "💍", "💎", "🎁", "🎁"]
    emoji_char = emoji_fb[idx] if idx < len(emoji_fb) else "🎁"
    text = (f"<b>{emoji_char} Выбран подарок</b>\n\n"
            f"<b>{price} {E_STAR}</b>\n\n"
            f"{EMOJI['wallet']} Баланс: {balance_stars} {E_STAR}")

    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    except Exception:
        await callback.message.answer(text, parse_mode="HTML", reply_markup=kb)
    _answer_soon(callback)


@dp.callback_query(F.data.startswith("gift_buy_"))
async def gift_buy(callback: CallbackQuery, state: FSMContext):
    """Покупка подарка - списываем звезды и отправляем подарок."""
    await state.clear()
    uid = callback.from_user.id
    parts = callback.data.split("_")
    if parts[1] == "select":
        # gift_buy_select_{idx}_{price}
        idx = int(parts[3])
        price = int(parts[4])
    else:
        # gift_buy_{name}_{price}
        name = parts[2]
        price = int(parts[3])

    user = await get_user(uid) or {}
    balance = _avail(user)
    balance_stars = int(balance / USD_PER_STAR)

    if balance_stars < price:
        await callback.answer("Недостаточно звезд", show_alert=True)
        return

    # Списываем звезды
    amount_usd = price * USD_PER_STAR
    async with connect_db() as db:
        await db.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (amount_usd, uid))
        await db.commit()

    # Отправляем подарок пользователю
    emoji_id = _GIFTS[idx][0]
    try:
        await bot.send_gift(uid, emoji_id, text="Тем, благодаря кому FLOWLY становится больше ❤️")
    except Exception as e:
        print(f"send_gift failed: {e}")
        await callback.answer("Ошибка отправки подарка", show_alert=True)
        return

    # Удаляем сообщение с выбором подарка и возвращаемся на экран вывода
    chat_id = callback.message.chat.id
    await _del_main(chat_id, uid)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await send_wd_screen(callback, do_answer=False)
    await callback.answer("Подарок отправлен!")


async def _wd_error(user_id: int, text: str):
    await bot.send_message(
        user_id, f"<b>{text}</b>", parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Главное меню", callback_data="back",
                                 icon_custom_emoji_id="5257963315258204021")]]))


@dp.message(WDStates.amount_stars)
async def wd_amount_stars(message: Message, state: FSMContext):
    uid = message.from_user.id
    try:
        amount_stars = int(message.text.strip())
    except (ValueError, AttributeError):
        await _wd_error(uid, f"{EMOJI['warn']} Введите целое число.")
        return
    if amount_stars < MIN_WD_STARS:
        await _wd_error(uid, f"{EMOJI['warn']} Минимальный вывод {MIN_WD_STARS} {E_STAR}")
        return
    if amount_stars > MAX_WD_STARS:
        await _wd_error(uid, f"{EMOJI['warn']} Максимальный вывод {MAX_WD_STARS:,} {E_STAR}")
        return
    user = await get_user(uid) or {}
    amount_usd = round(amount_stars * USD_PER_STAR, 6)
    balance, hold = _avail(user), _held(user)
    if amount_usd > balance + 1e-9:
        await _wd_error(uid, f"{EMOJI['warn']} Недостаточно средств на балансе")
        return
    await state.update_data(wd_amount_usd=amount_usd, wd_amount_stars=amount_stars,
                            wd_amount_msg=message.message_id)
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Подтвердить", callback_data="wd_confirm",
                             icon_custom_emoji_id="5348445670455943636"),
        InlineKeyboardButton(text="Отменить", callback_data="wd_cancel",
                             icon_custom_emoji_id="5346162259682960806"),
    ]])
    await message.answer(
        f"{EMOJI['check']} <b>Подтверждение вывода\n\n"
        f"{EMOJI['star']} Сумма: {amount_stars} {E_STAR} (≈ ${amount_usd:.4f})\n\n"
        f"{EMOJI['wallet']} Ваш баланс: {fmt_rich(balance, 'stars')}\n"
        f"{EMOJI['clock']} На удержании: {fmt_rich(hold, 'stars')}\n"
        f"{EMOJI['refresh']} После вывода: {fmt_rich(balance - amount_usd, 'stars')}\n\n"
        f"{EMOJI['doc']} {amount_stars} {E_STAR} будут отправлены по вашему username через fragment.com\n\n"
        f"{EMOJI['question']} Вы действительно подтверждаете вывод?</b>",
        parse_mode="HTML", reply_markup=kb)
    await state.set_state(WDStates.crypto_confirm)


@dp.message(WDStates.amount_usdt)
async def wd_amount_usdt(message: Message, state: FSMContext):
    uid = message.from_user.id
    try:
        amount_usd = float((message.text or "").strip().replace(",", "."))
    except ValueError:
        await _wd_error(uid, f"{EMOJI['warn']} Введите число (например: 10.5)")
        return
    if amount_usd < MIN_WD_USD or amount_usd > MAX_WD_USD:
        await _wd_error(uid, f"{EMOJI['warn']} Сумма от ${MIN_WD_USD} до ${MAX_WD_USD}")
        return
    user = await get_user(uid) or {}
    balance, hold = _avail(user), _held(user)
    if amount_usd > balance + 1e-9:
        await _wd_error(uid, f"{EMOJI['warn']} Недостаточно средств на балансе")
        return
    await state.update_data(wd_amount_usd=amount_usd, wd_amount_msg=message.message_id)
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Подтвердить", callback_data="wd_confirm",
                             icon_custom_emoji_id="5348445670455943636"),
        InlineKeyboardButton(text="Отменить", callback_data="wd_cancel",
                             icon_custom_emoji_id="5346162259682960806"),
    ]])
    await message.answer(
        f"{EMOJI['check']} <b>Подтверждение вывода\n\n"
        f"{EMOJI['card']} Сумма: ${amount_usd:.4f}\n\n"
        f"{EMOJI['wallet']} Ваш баланс: {fmt_rich(balance, 'usdt')}\n"
        f"{EMOJI['clock']} На удержании: {fmt_rich(hold, 'usdt')}\n"
        f"{EMOJI['refresh']} После вывода: {fmt_rich(balance - amount_usd, 'usdt')}\n\n"
        f"{EMOJI['question']} Вы действительно подтверждаете вывод?</b>",
        parse_mode="HTML", reply_markup=kb)
    await state.set_state(WDStates.crypto_confirm)


@dp.callback_query(F.data == "wd_cancel")
async def wd_cancel(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    try:
        await callback.message.delete()
    except Exception:
        pass
    mid = data.get("wd_amount_msg")
    if mid:
        try:
            await bot.delete_message(callback.from_user.id, mid)
        except Exception:
            pass
    user = await get_user(callback.from_user.id) or {}
    await send_wd_screen(callback)
    await state.clear()


async def _wd_admin_text(wid: int, user: dict, amount_usd: float,
                         method: str, ucur: str) -> str:
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM credits WHERE user_id=? AND kind='task' AND status != 'clawed'",
            (user["user_id"],))
        tasks_done = (await cur.fetchone())[0] or 0
        _children_all = await _ref_children_all()
        refs_total = len(_descendants(_children_all, user["user_id"]))
    m_name = {"stars": "Звёзды (fragment)", "cryptobot": "CryptoBot",
              "xrocket": "xRocket"}.get(method, method)
    amt_disp = f"{amount_usd / USD_PER_STAR:.0f} {E_STAR}" if ucur == "stars" else f"${amount_usd:.4f}"
    return (
        f"<b>{EMOJI['card']} Новая заявка на вывод — {m_name}\n\n"
        f"{EMOJI['user']} ID: <code>{user['user_id']}</code>\n"
        f"Username: @{user.get('username') or 'отсутствует'}\n\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"{EMOJI['wallet']} Запрошено: {amt_disp}\n"
        f"{EMOJI['wallet']} Баланс: {fmt_rich(_avail(user), ucur)}\n"
        f"{EMOJI['clock']} На удержании: {fmt_rich(_held(user), ucur)}\n"
        f"{EMOJI['refresh']} На рефералке: {fmt_rich((user.get('ref_balance') or 0) + (user.get('ref_held') or 0), ucur)}\n\n"
        f"{EMOJI['tasks']} Заданий выполнено: <code>{tasks_done}</code>\n"
        f"{EMOJI['group']} Рефералов (3 ур.): <code>{refs_total}</code></b>"
    )


@dp.callback_query(F.data == "wd_confirm")
async def wd_confirm(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    data = await state.get_data()
    amount_usd = data.get("wd_amount_usd")
    if amount_usd is None:
        await callback.answer("Заявка не найдена", show_alert=True)
        await state.clear()
        return
    user = await get_user(uid)
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return
    balance = _avail(user)
    if amount_usd > balance + 1e-9:
        await callback.answer("Недостаточно баланса", show_alert=True)
        return
    ucur = user.get("currency") or "usdt"
    method = "stars" if ucur == "stars" else data.get("wd_method", "cryptobot")
    task_bal = user.get("balance") or 0.0
    rem = max(0.0, amount_usd - min(amount_usd, task_bal))
    async with connect_db() as db:
        await db.execute(
            "UPDATE users SET balance = MAX(0, balance - ?) WHERE user_id=?",
            (amount_usd, uid))
        if rem > 0:
            await db.execute(
                "UPDATE users SET ref_balance = MAX(0, ref_balance - ?) WHERE user_id=?",
                (rem, uid))
        cur = await db.execute(
            "INSERT INTO withdrawals (user_id, amount_usd, currency, method, status, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (uid, amount_usd, ucur, method, "pending", int(time.time())))
        wid = cur.lastrowid
        await db.commit()
    wd_pending[wid] = {"user_id": uid, "amount_usd": amount_usd,
                      "method": method, "ucur": ucur}
    try:
        await callback.message.delete()
    except Exception:
        pass
    mid = data.get("wd_amount_msg")
    if mid:
        try:
            await bot.delete_message(uid, mid)
        except Exception:
            pass
    amt_disp = f"{amount_usd / USD_PER_STAR:.0f} {E_STAR}" if ucur == "stars" else f"${amount_usd:.4f}"
    admin_text = await _wd_admin_text(wid, user, amount_usd, method, ucur)
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Одобрить", callback_data=f"wd_ok_{wid}",
                             icon_custom_emoji_id="5348445670455943636"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"wd_no_{wid}",
                             icon_custom_emoji_id="5346162259682960806"),
    ]])
    try:
        await bot.send_message(ADMIN_ID, admin_text, parse_mode="HTML", reply_markup=kb)
    except Exception as e:
        print(f"wd admin notify failed: {e}")
    rich = InputRichMessage(html=_rh((
        f'<h1>{EMOJI["card"]} Заявка на вывод</h1>\n'
        f'<b>{EMOJI["check"]} {amt_disp} поставлена в очередь\n\n'
        f'{EMOJI["doc"]} Не отписывайтесь от заданий в течение срока холда — '
        f'иначе награда будет списана. После одобрения средства поступят автоматически.</b>')))
    try:
        await bot.edit_message_text(
            None, chat_id=callback.message.chat.id,
            message_id=callback.message.message_id,
            rich_message=rich, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Главное меню", callback_data="back",
                                     icon_custom_emoji_id="5257963315258204021")]]))
        _LAST_EDIT.pop(callback.message.message_id, None)
    except Exception:
        await callback.message.answer(_rich_to_plain(rich.html), reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="Главное меню", callback_data="back",
                                                 icon_custom_emoji_id="5257963315258204021")]]))
    await state.clear()
    await callback.answer("Заявка отправлена")


async def _wd_refund(wid: int) -> dict | None:
    pend = wd_pending.pop(wid, None)
    if not pend:
        async with connect_db() as db:
            cur = await db.execute(
                "SELECT user_id, amount_usd, method, currency FROM withdrawals WHERE id=?",
                (wid,))
            row = await cur.fetchone()
        if row:
            pend = {"user_id": row[0], "amount_usd": row[1],
                    "method": row[2], "ucur": row[3]}
    if not pend:
        return None
    async with connect_db() as db:
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id=?",
                         (pend["amount_usd"], pend["user_id"]))
        await db.commit()
    return pend


@dp.callback_query(F.data.startswith("wd_ok_"))
async def wd_admin_ok(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    wid = int(callback.data.split("_")[2])
    pend = wd_pending.get(wid)
    if not pend:
        await callback.answer("Заявка не найдена", show_alert=True)
        return
    method = pend["method"]
    amt_disp = f"{pend['amount_usd'] / USD_PER_STAR:.2f} {E_STAR}" if pend["ucur"] == "stars" else f"${pend['amount_usd']:.4f}"
    
    # Для всех методов - успешный вывод
    async with connect_db() as db:
        await db.execute("UPDATE withdrawals SET status='paid' WHERE id=?", (wid,))
        await db.commit()
    wd_pending.pop(wid, None)
    
    # Определяем фото для выплаты
    payout_fid = WD_PAYOUT_FID.get(method, WD_PAYOUT_FID.get("default", ""))
    
    # Обновляем сообщение админа
    try:
        await callback.message.edit_text(
            callback.message.html_text + f"\n\n{EMOJI['check']} <b>Успешный вывод</b>",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    except Exception:
        pass
    
    # Отправляем пользователю с фото
    try:
        m_name = {"stars": "Звёзды (fragment)", "cryptobot": "CryptoBot", "xrocket": "xRocket"}.get(method, method)
        rich = InputRichMessage(
            html=_rh(f'<img src="tg://photo?id=payout"/><h1>{EMOJI["check"]} Успешный вывод</h1><br><b>{amt_disp} ({m_name}) зачислены</b>'),
            media=[InputRichMessageMedia(id="payout", media=InputMediaPhoto(media=payout_fid))] if payout_fid else []
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Главное меню", callback_data="back",
                                 icon_custom_emoji_id="5257963315258204021")]
        ])
        await bot.send_rich_message(pend["user_id"], rich, reply_markup=kb)
    except Exception:
        # Fallback
        await bot.send_message(
            pend["user_id"],
            f"<b>{EMOJI['check']} Вывод {amt_disp} успешно зачислен</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Главное меню", callback_data="back",
                                     icon_custom_emoji_id="5257963315258204021")]]))
    
    # Отправляем в канал выплат с фото
    if CHANNEL_ID_TASKS and payout_fid:
        try:
            m_name = {"stars": "Звёзды (fragment)", "cryptobot": "CryptoBot", "xrocket": "xRocket"}.get(method, method)
            rich = InputRichMessage(
                html=_rh(f'<img src="tg://photo?id=payout"/><h1>{EMOJI["money"]} Успешный вывод!</h1><br>'
                         f'{EMOJI["user"]} ID: <code>{pend["user_id"]}</code><br>'
                         f'{EMOJI["wallet"]} Сумма: {amt_disp} ({m_name})'),
                media=[InputRichMessageMedia(id="payout", media=InputMediaPhoto(media=payout_fid))]
            )
            await bot.send_rich_message(int(CHANNEL_ID_TASKS), rich)
        except Exception as e:
            print(f"wd channel post failed: {e}")
    
    await callback.answer("Вывод подтверждён")


@dp.callback_query(F.data.startswith("wd_no_"))
async def wd_admin_no(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    wid = int(callback.data.split("_")[2])
    pend = await _wd_refund(wid)
    async with connect_db() as db:
        await db.execute("UPDATE withdrawals SET status='declined' WHERE id=?", (wid,))
        await db.commit()
    try:
        await callback.message.edit_text(
            callback.message.html_text + f"\n\n{EMOJI['warn']} <b>Вывод отменён, средства возвращены</b>",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=[]))
    except Exception:
        pass
    if pend:
        try:
            await bot.send_message(
                pend["user_id"],
                f"<b>{EMOJI['warn']} Ваша заявка на вывод отклонена, средства возвращены на баланс</b>",
                parse_mode="HTML")
        except Exception:
            pass
    await callback.answer("Отклонено")


@dp.message(WDStates.admin_link)
async def wd_admin_link(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    data = await state.get_data()
    wid = data.get("wd_link_id")
    pend = wd_pending.pop(wid, None) if wid else None
    if not pend:
        await state.clear()
        return
    link = (message.text or "").strip()
    try:
        await message.delete()
    except Exception:
        pass
    async with connect_db() as db:
        await db.execute("UPDATE withdrawals SET status='paid' WHERE id=?", (wid,))
        await db.commit()
    m_name = "xRocket" if pend["method"] == "xrocket" else "CryptoBot"
    amt_disp = f"${pend['amount_usd']:.4f}"
    
    # Фото для выплаты
    payout_fid = WD_PAYOUT_FID.get(pend["method"], WD_PAYOUT_FID.get("default", ""))
    
    # Отправляем пользователю
    try:
        if payout_fid:
            rich = InputRichMessage(
                html=_rh(f'<img src="tg://photo?id=payout"/><h1>{EMOJI["check"]} Успешный вывод</h1><br><b>{amt_disp} ({m_name}) зачислены</b>'),
                media=[InputRichMessageMedia(id="payout", media=InputMediaPhoto(media=payout_fid))]
            )
            kb = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Главное меню", callback_data="back",
                                     icon_custom_emoji_id="5257963315258204021")]
            ])
            await bot.send_rich_message(pend["user_id"], rich, reply_markup=kb)
        else:
            await bot.send_message(
                pend["user_id"],
                f"<b>{EMOJI['check']} Ваша заявка на вывод {amt_disp} ({m_name}) одобрена!\n\n"
                f"{EMOJI['link']} Ссылка для получения средств:</b>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Активировать чек", url=link, style="success",
                                         icon_custom_emoji_id="5346248111784240187")]]))
    except Exception as e:
        print(f"wd link send failed: {e}")
    
    # Отправляем в канал выплат с фото
    if CHANNEL_ID_TASKS and payout_fid:
        try:
            rich = InputRichMessage(
                html=_rh(f'<img src="tg://photo?id=payout"/><h1>{EMOJI["money"]} Успешный вывод!</h1><br>'
                         f'{EMOJI["user"]} ID: <code>{pend["user_id"]}</code><br>'
                         f'{EMOJI["wallet"]} Сумма: {amt_disp} ({m_name})'),
                media=[InputRichMessageMedia(id="payout", media=InputMediaPhoto(media=payout_fid))]
            )
            await bot.send_rich_message(int(CHANNEL_ID_TASKS), rich)
        except Exception as e:
            print(f"wd channel post failed: {e}")
    
    await state.clear()


# ---------- sponsor ledger: credits / holds / clawbacks ----------

_INSTANT_RE = re.compile(r"startapp|[?&]start=|/app\?", re.I)
_ADAPTERS = {}


def _is_instant_url(url: str) -> bool:
    u = (url or "").lower()
    if u.startswith("linkni://"):
        return True
    if "t.me/" not in u and "telegram.me/" not in u:
        return False
    return bool(_INSTANT_RE.search(u))


def _hold_seconds(source: str) -> int:
    return int(HOLD_HOURS.get(source, HOLD_DEFAULT_H) * 3600)


_LEARNED_RW = {}  # kv_key -> (ts, reward)
_LEARNED_TTL = 300


async def _kv_reward(k: str) -> float:
    ent = _LEARNED_RW.get(k)
    if ent and time.time() - ent[0] < _LEARNED_TTL:
        return ent[1]
    r = 0.0
    try:
        async with connect_db() as db:
            cur = await db.execute("SELECT v FROM kv WHERE k=?", (k,))
            row = await cur.fetchone()
            if row:
                v = str(row[0])
                if "|" in v:
                    s, c = v.split("|", 1)
                    r = float(s) / max(1.0, float(c))
                else:
                    r = float(v)
    except Exception:
        pass
    _LEARNED_RW[k] = (time.time(), r)
    return r


async def _learned_reward(source: str, url: str, ext_id: str = "") -> float:
    """Выученная цена: kv по ext_id оффера -> kv по url -> sponsors.reward."""
    if ext_id:
        r = await _kv_reward(f"lr:{source}:{ext_id}")
        if r > 0:
            return r
    r = await _kv_reward(f"lr:{source}:{url}")
    if r > 0:
        return r
    try:
        async with aiosqlite.connect(SP_DB) as db:
            cur = await db.execute(
                "SELECT reward FROM sponsors WHERE source=? AND url=? "
                "AND reward > 0 ORDER BY id DESC LIMIT 1", (source, url))
            row = await cur.fetchone()
            return float(row[0]) if row else 0.0
    except Exception:
        return 0.0


def _kind_guess(url: str) -> str:
    u = (url or "").lower()
    if "startapp" in u or "start=" in u:
        return "bot"
    if "/+" in u or "joinchat" in u:
        return "group"
    if "t.me/" not in u:
        return "link"
    return "channel"


async def _sponsor_price_usd(source: str, url: str, api_reward: float,
                             ext_id: str = "", kind: str = "") -> float:
    """Цена спонсора в USD: api reward -> выученная из вебхуков -> фикс."""
    r = float(api_reward or 0)
    if r <= 0:
        r = await _learned_reward(source, url, ext_id)
    return await pricing.price_usd(source, r, kind or _kind_guess(url))


async def _share_usd(source: str, url: str, revenue: float,
                     ext_id: str = "") -> float:
    """Доля юзера (40% от цены спонсора) в USD: факт revenue -> оценка по цене."""
    from sponsors_core import pricing
    if revenue and revenue > 0:
        return (await pricing.to_usd(source, revenue)) * TASKS_USER_SHARE
    price = await _sponsor_price_usd(source, url, 0.0, ext_id)
    return price * TASKS_USER_SHARE


async def _verify_still_unsub(source: str, user_id: int, url: str) -> bool:
    """Повторная проверка отписки через адаптер. True = отписка подтверждена."""
    try:
        from sponsors_core.adapters import get_adapter
        from sponsors_core.models import Sponsor
        if source not in _ADAPTERS:
            cfg = {"bot_name": "tasks"}
            if PROXY_URL:
                cfg["proxy"] = PROXY_URL
            _ADAPTERS[source] = get_adapter(source, cfg)
        ad = _ADAPTERS.get(source)
        if not ad or not hasattr(ad, "verify_subscription"):
            return True
        subscribed = await ad.verify_subscription(user_id, Sponsor(source=source, url=url))
        return not subscribed
    except Exception as e:
        print(f"verify unsub failed {source} user={user_id}: {e}")
        return True


def _month_span(y: int, m: int):
    start = calendar.timegm((y, m, 1, 0, 0, 0))
    end = calendar.timegm((y + (1 if m == 12 else 0), 1 if m == 12 else m + 1,
                          1, 0, 0, 0)) - 1
    return start, end


async def _piggy_event(y: int, m: int):
    key = f"{y}-{m:02d}"
    async with connect_db() as db:
        cur = await db.execute(
            f"SELECT {_PIGGY_COLS} FROM piggy_events WHERE key=?", (key,))
        row = await cur.fetchone()
        if row:
            return row
        s, e = _month_span(y, m)
        await db.execute(
            "INSERT INTO piggy_events(key,title,month,start_ts,end_ts,status,created_at) "
            "VALUES(?,?,?,?,?,'active',?)",
            (key, _piggy_title(y, m), key, s, e, int(time.time())))
        await db.commit()
        cur = await db.execute(
            f"SELECT {_PIGGY_COLS} FROM piggy_events WHERE key=?", (key,))
        return await cur.fetchone()


async def _piggy_current():
    t = time.gmtime()
    ev = await _piggy_event(t.tm_year, t.tm_mon)
    if ev and ev[7] == "active" and int(time.time()) <= ev[5]:
        return ev
    return None


async def _piggy_add(uid: int, url: str, share: float, kind: str = "") -> None:
    if share <= 0:
        return
    ev = await _piggy_current()
    if not ev:
        return
    month = int(ev[3][5:7])
    amt = share * _piggy_share(month)
    async with connect_db() as db:
        cur = await db.execute(
            "INSERT OR IGNORE INTO piggy_contrib(event_id,user_id,url,amount_usd,created_at,kind) "
            "VALUES(?,?,?,?,?,?)", (ev[0], uid, url, amt, int(time.time()), kind))
        if cur.rowcount:
            await db.execute(
                "UPDATE piggy_events SET pool_usd=pool_usd+? WHERE id=?", (amt, ev[0]))
        await db.commit()


async def _piggy_remove(uid: int, url: str) -> None:
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT id, event_id, amount_usd FROM piggy_contrib "
            "WHERE user_id=? AND url=? AND clawed=0", (uid, url))
        rows = await cur.fetchall()
        for cid, eid, amt in rows:
            await db.execute("UPDATE piggy_contrib SET clawed=1 WHERE id=?", (cid,))
            await db.execute(
                "UPDATE piggy_events SET pool_usd=MAX(0,pool_usd-?) WHERE id=?",
                (amt, eid))
        await db.commit()


async def _piggy_finalize_due() -> None:
    now = int(time.time())
    async with connect_db() as db:
        cur = await db.execute(
            f"SELECT {_PIGGY_COLS} FROM piggy_events "
            "WHERE status='active' AND end_ts < ?", (now,))
        evs = await cur.fetchall()
    for ev in evs:
        await _piggy_finalize(ev)


async def _piggy_finalize(ev) -> None:
    eid, title, month = ev[0], ev[2], ev[3]
    now = int(time.time())
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT user_id, COUNT(*), COALESCE(SUM(amount_usd),0), MIN(created_at) "
            "FROM piggy_contrib WHERE event_id=? AND clawed=0 GROUP BY user_id",
            (eid,))
        rows = await cur.fetchall()
        rows.sort(key=lambda r: (-r[1], -r[2], r[3]))
        pool = ev[6]
        winners = []
        for place, pct in PIGGY_PRIZES:
            if place > len(rows):
                break
            r = rows[place - 1]
            amt = pool * pct
            winners.append((place, r[0], r[1], amt))
            await db.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id=?", (amt, r[0]))
            await db.execute(
                "INSERT INTO credits(user_id,amount_usd,kind,level,url,status,"
                "release_at,created_at) VALUES(?,?,'piggy',0,'','released',NULL,?)",
                (r[0], amt, now))
            await db.execute(
                "INSERT INTO piggy_winners(event_id,place,user_id,tickets,amount_usd,"
                "created_at) VALUES(?,?,?,?,?,?)",
                (eid, place, r[0], r[1], amt, now))
        await db.execute(
            "UPDATE piggy_events SET status='finished', finished_at=? WHERE id=?",
            (now, eid))
        await db.commit()
    
    if winners:
        # Generate results image and save file_id
        try:
            total_tickets = sum(r[1] for r in rows)
            # Получаем инфо о юзерах для рендера
            winner_ids = [w[1] for w in winners]
            ph = ",".join("?" * len(winner_ids))
            async with connect_db() as db:
                cur = await db.execute(
                    f"SELECT user_id, full_name, username, currency FROM users WHERE user_id IN ({ph})",
                    tuple(winner_ids))
                user_info = {r[0]: (r[1], r[2], r[3] or "usdt") for r in await cur.fetchall()}
            
            final_winners = []
            for place, uid, tickets, amt in winners:
                fn, un, cur = user_info.get(uid, (None, None, "usdt"))
                name = " ".join(w for w in (fn or "").split() if not w.startswith("@")) or (un if un else str(uid))
                final_winners.append((place, uid, tickets, amt, un or f"user{uid}", fn or f"User{uid}", cur))
            
            png = await render_piggy_results_async(final_winners, pool, total_tickets)
            if png:
                from aiogram.types import BufferedInputFile
                msg = await bot.send_photo(ADMIN_ID, BufferedInputFile(png, "piggy_results.png"))
                fid = msg.photo[-1].file_id
                async with connect_db() as db:
                    await db.execute("UPDATE piggy_events SET results_fid=? WHERE id=?", (fid, eid))
                    await db.commit()
        except Exception as e:
            print(f"piggy results image failed: {e}")
        
        try:
            await _piggy_announce(ev, winners)
        except Exception as e:
            print(f"piggy announce failed: {e}")


async def _piggy_announce(ev, winners, rows, pool) -> None:
    y, m = int(ev[3][:4]), int(ev[3][5:7])
    label = f"{_MONTHS_RU[m - 1]} • {y}"
    medals = ["🥇", "🥈", "🥉", "4.", "5."]
    ids = [w[1] for w in winners]
    ph = ",".join("?" * len(ids))
    async with connect_db() as db:
        cur = await db.execute(
            f"SELECT user_id, full_name, username, currency FROM users "
            f"WHERE user_id IN ({ph})", tuple(ids))
        info = {r[0]: r[1:] for r in await cur.fetchall()}
    lines = []
    dms = []
    for place, uid, tickets, amt in winners:
        fn, un, ucur = info.get(uid, (None, None, None))
        name = " ".join(w for w in (fn or "").split() if not w.startswith("@")) \
            or (f"@{un}" if un else str(uid))
        disp = (f"{int(_floor_stars(amt / USD_PER_STAR))} {E_STAR}" if ucur == "stars"
                else f"{amt:.4f} $")
        lines.append(f"<b>{medals[place - 1]} {escape(name)}</b> — <b>{disp}</b>")
        dms.append((uid, place, disp, ucur, amt))
    # Rich announcement to channels (now handles both channels)
    try:
        await _piggy_announce_rich(ev, winners, rows, pool)
    except Exception as e:
        print(f"piggy rich announce failed: {e}")
    for uid, place, disp, ucur, amt in dms:
        try:
            period_name = ev[2]
            reward_text = (f"{int(_floor_stars(amt / USD_PER_STAR))} {E_STAR}" if ucur == "stars"
                         else f"{amt:.4f} $")
            # Используем фото итогов копилки (results_fid)
            results_fid = ev[10] if len(ev) > 10 else ""  # results_fid is 11th column (index 10)
            media_fid = results_fid or "AgACAgIAAxkBAAIB12saS1jZhuOvdjhgx54AAeLDt91y2gAC-xxrGzAD0EjkXapt5gvLGwEAAwIAA3kAAz0E"
            html = (
                f'<img src="tg://photo?id=piggy_result"/>\n'
                f'<tg-emoji emoji-id="5348375383316146088">🏆</tg-emoji> <h1>Поздравляем!</h1><br><br>'
                f'<tg-emoji emoji-id="5348035114532122116">🚀</tg-emoji> <b>Вы заняли {place} место в {period_name} копилочке!</b><br><br>'
                f'<tg-emoji emoji-id="5345916304085790027">🎁</tg-emoji> <b>На баланс начислено {reward_text}</b>'
            )
            kb = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Закрыть", callback_data="notif_close",
                                     style="danger",
                                     icon_custom_emoji_id="5346162259682960806")
            ]])
            await bot.send_rich_message(
                uid,
                InputRichMessage(
                    html=_rh(html),
                    media=[InputRichMessageMedia(id="piggy_result", media=InputMediaPhoto(media=media_fid))]
                ),
                reply_markup=kb)
        except Exception:
            pass


async def _piggy_announce_rich(ev, winners, all_rows, pool_usd: float) -> None:
    """Rich-сообщение с итогами копилочки — шлём админу с фото вверху, затем форвардим в каналы (премиум эмодзи)."""
    period_name = ev[2]  # "Новогодней" и т.д.
    # Даты периода: вычисляем из месяца события (ev[3] = "2026-12"), а не из БД (там могут быть тестовые/неверные значения)
    try:
        y, m = map(int, ev[3].split("-"))
    except Exception:
        y, m = time.gmtime(ev[4])[0], time.gmtime(ev[4])[1]
    import calendar
    start_ts = calendar.timegm((y, m, 1, 0, 0, 0))
    end_ts = calendar.timegm((y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1, 0, 0, 0)) - 1
    start_date = time.strftime("%d.%m.%y", time.gmtime(start_ts))
    end_date = time.strftime("%d.%m.%y", time.gmtime(end_ts))
    period_range = f"{start_date} — {end_date}"
    # Общее количество билетов
    total_tickets = sum(r[1] for r in all_rows)
    # Уникальные участники (по user_id)
    total_participants = len(set(r[0] for r in all_rows))
    # ID победителей
    winner_ids = [w[1] for w in winners]
    ph = ",".join("?" * len(winner_ids)) if winner_ids else ""
    info = {}
    winner_currencies = {}
    if winner_ids:
        async with connect_db() as db:
            cur = await db.execute(
                f"SELECT user_id, full_name, username, currency FROM users WHERE user_id IN ({ph})",
                tuple(winner_ids))
            for iud, fn, un, uc in await cur.fetchall():
                info[iud] = (fn, un)
                winner_currencies[iud] = uc or "usdt"
    # Строки таблицы призовых мест — номера мест обычным текстом (премиум ID номеров невалидны)
    table_rows = []
    for place, uid, tickets, amt in winners:
        fn, un = info.get(uid, (None, None))
        name = " ".join(w for w in (fn or "").split() if not w.startswith("@")) \
            or (un if un else str(uid))
        clean_name = _clean_name(name)
        # Фулл нэйм жирным и кликабельным по user_id
        clickable_name = f'<a href="tg://user?id={uid}"><b>{escape(clean_name)}</b></a>'
        # Награда в валюте пользователя с округлением в меньшую сторону
        ucur = winner_currencies.get(uid, "usdt")
        if ucur == "stars":
            amt_val = int(_floor_stars(amt / USD_PER_STAR))
            reward_text = f"{amt_val} {E_STAR}"
        else:
            amt_val = _floor_usd(amt)
            reward_text = f"{amt_val:.2f} $"
        # Шанс
        chance = (tickets / max(1, total_tickets) * 100) if total_tickets else 0
        chance_str = f"{chance:.1f}".rstrip("0").rstrip(".") or "0"
        # Премиум эмодзи для номеров мест (1-9, 10=1+0) — как в топе игроков
        keycap_ids = ("5244512332385639127", "5244495517588676803",
                      "5242722464894574225", "5242361339749369334",
                      "5244704540762073003", "5242291220113287594",
                      "5242413175709656965", "5242338318724653609",
                      "5244593309699040788")
        zero = '<tg-emoji emoji-id="5242611976860886093">0⃣</tg-emoji>'
        keycap_fb = ["1⃣", "2⃣", "3⃣", "4⃣", "5⃣", "6⃣", "7⃣", "8⃣", "9⃣"]
        place_emoji_arr = [f'<tg-emoji emoji-id="{i}">{keycap_fb[n]}</tg-emoji>'
                           for n, i in enumerate(keycap_ids)]

        def _keycap(place: int) -> str:
            if place <= 9:
                return place_emoji_arr[place - 1]
            return f'<tg-emoji emoji-id="5244512332385639127">1⃣</tg-emoji>{zero}'

        table_rows.append(
            f'{_keycap(place)} {clickable_name} — <b>{reward_text}</b> <i>• {chance_str}% ({tickets} билетов)</i>'
        )
    # Следующая копилка: начинается 1-го числа следующего месяца, заканчивается последним днём того же месяца
    next_month = (m % 12) + 1
    next_year = y + (1 if next_month == 1 else 0)
    # 1-е число следующего месяца 00:00 UTC
    import calendar
    next_start_ts = calendar.timegm((next_year, next_month, 1, 0, 0, 0))
    # Последний день следующего месяца 23:59:59 UTC
    last_day = calendar.monthrange(next_year, next_month)[1]
    next_end_ts = calendar.timegm((next_year, next_month, last_day, 23, 59, 59))
    next_start = time.strftime("%d.%m.%y", time.gmtime(next_start_ts))
    next_end = time.strftime("%d.%m.%y", time.gmtime(next_end_ts))
    next_range = f"{next_start} — {next_end}"
    # Rich HTML — фото подключается через media параметр, ссылаемся на него через <img> в HTML
    pool_usd_floor = _floor_usd(pool_usd)
    pool_stars_floor = _floor_stars(pool_usd / USD_PER_STAR)
    # period_name в родительном падеже (Новогодней, Зимней и т.д.) - в заголовке "Итоги новогодней копилочки" пишется с малой буквы
    period_for_title = period_name.lower()
    html = (
        f'<img src="tg://photo?id=piggy_result"/>'
        f'<h1>{EMOJI["trophy"]} <b>Итоги {escape(period_for_title)} копилочки</b></h1>'
        f'<blockquote>{EMOJI["clock"]} <b>{period_range}</b></blockquote><br>'
        f'{EMOJI["gift"]} <b>Призовой фонд: {pool_usd_floor:.2f} {E_USDT} / {pool_stars_floor:.2f} {E_STAR}</b><br>'
        f'{EMOJI["group"]} <b>Всего участников: {total_participants}</b><br>'
        f'{EMOJI["sparkles"]} <b>Всего билетов: {total_tickets}</b><br>'
        f'{EMOJI["profile"]} <b>Победители:</b>'
        f'<blockquote>'
        + "<br>".join(table_rows)
        + f'</blockquote><br>'
        f'{EMOJI["rocket"]} <b>Новая зимняя копилочка запустилась!</b><br>'
        f'{EMOJI["clock"]} <b>Время проведения: {next_range}</b>'
    )
    # Используем фото итогов копилки (results_fid) для каналов
    admin_results_fid = ev[10] if len(ev) > 10 else ""  # results_fid is 11th column (index 10)
    media_fid = admin_results_fid or "AgACAgIAAxkBAAIB12saS1jZhuOvdjhgx54AAeLDt91y2gAC-xxrGzAD0EjkXapt5gvLGwEAAwIAA3kAAz0E"
    
    rich = InputRichMessage(
        html=_rh(html),
        media=[InputRichMessageMedia(id="piggy_result", media=InputMediaPhoto(media=media_fid))]
    )
    # Отправляем в канал выплат (FLOWLYcash)
    if CHANNEL_ID_TASKS:
        try:
            await bot.send_rich_message(int(CHANNEL_ID_TASKS), rich)
        except Exception as e:
            print(f"piggy rich to payments channel failed: {e}")
    # Отправляем в канал новостей (FLOWLYnews)
    if NEWS_CHANNEL_ID and NEWS_CHANNEL_ID != CHANNEL_ID_TASKS:
        try:
            await bot.send_rich_message(int(NEWS_CHANNEL_ID), rich)
        except Exception as e:
            print(f"piggy rich to news channel failed: {e}")
    # Также шлём админу
    try:
        await bot.send_rich_message(ADMIN_ID, rich)
    except Exception as e:
        print(f"piggy rich admin send failed: {e}")


@dp.message(Command("test_k"))
async def cmd_test_k(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    # Тестовые данные: создаем фейковое событие и победителей
    now = int(time.time())
    ev = (1, "2026-12", "Новогодней", "2026-12", now - 86400*30, now, 100.0, "finished", now - 86400*30, now)
    # Фейковые участники
    all_rows = [
        (12345, 50, 5.0, now - 86400*10),
        (12346, 30, 3.0, now - 86400*5),
        (12347, 20, 2.0, now - 86400*3),
        (12348, 10, 1.0, now - 86400*2),
        (12349, 5, 0.5, now - 86400*1),
        (12350, 3, 0.3, now - 86400*1),
    ]
    all_rows.sort(key=lambda r: (-r[1], -r[2], r[3]))
    pool = 100.0
    winners = []
    for place, pct in PIGGY_PRIZES:
        if place > len(all_rows):
            break
        r = all_rows[place - 1]
        amt = pool * pct
        winners.append((place, r[0], r[1], amt))
    await _piggy_announce_rich(ev, winners, all_rows, pool)
    await message.answer("<b>✅ Test rich piggy announcement sent</b>", parse_mode="HTML")


@dp.message(Command("test_piggy_results"))
async def cmd_test_piggy_results(message: Message):
    """Тест генерации картинки результатов Новогодней копилочки (1280x720) — реальные данные текущей копилки."""
    if message.from_user.id != ADMIN_ID:
        return
    
    # Получаем активную копилку
    now = int(time.time())
    async with connect_db() as db:
        cur = await db.execute(
            f"SELECT {_PIGGY_COLS} FROM piggy_events WHERE status='active' AND end_ts > ? ORDER BY end_ts LIMIT 1",
            (now,))
        ev = await cur.fetchone()
    
    if not ev:
        await message.answer("<b>Нет активной копилки</b>", parse_mode="HTML")
        return
    
    eid, period_name, month = ev[0], ev[2], ev[3]
    pool_usd = ev[6]
    
    # Получаем участников и билеты
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT user_id, COUNT(*), COALESCE(SUM(amount_usd),0), MIN(created_at) "
            "FROM piggy_contrib WHERE event_id=? AND clawed=0 GROUP BY user_id",
            (eid,))
        rows = await cur.fetchall()
    
    if not rows:
        await message.answer("<b>В копилке нет участников</b>", parse_mode="HTML")
        return
    
    # Сортируем по билетам (как при финализации)
    rows.sort(key=lambda r: (-r[1], -r[2], r[3]))
    
    # Берём топ-5 победителей с процентами из PIGGY_PRIZES
    winners = []
    for place, pct in PIGGY_PRIZES:
        if place > len(rows):
            break
        r = rows[place - 1]
        amt = pool_usd * pct
        winners.append((place, r[0], r[1], amt))
    
    # Получаем информацию о пользователях (имена, валюты)
    winner_ids = [w[1] for w in winners]
    ph = ",".join("?" * len(winner_ids))
    async with connect_db() as db:
        cur = await db.execute(
            f"SELECT user_id, full_name, username, currency FROM users WHERE user_id IN ({ph})",
            tuple(winner_ids))
        user_info = {r[0]: (r[1], r[2], r[3] or "usdt") for r in await cur.fetchall()}
    
    # Формируем итоговый список победителей для рендера
    final_winners = []
    for place, uid, tickets, amt in winners:
        fn, un, cur = user_info.get(uid, (None, None, "usdt"))
        name = " ".join(w for w in (fn or "").split() if not w.startswith("@")) or (un if un else str(uid))
        final_winners.append((place, uid, tickets, amt, un or f"user{uid}", fn or f"User{uid}", cur))
    
    total_tickets = sum(r[1] for r in rows)
    
    # Временный фикс: используем заданный file_id если env не задан
    global _PIGGY_RESULTS_FID
    if not _PIGGY_RESULTS_FID:
        _PIGGY_RESULTS_FID = "AgACAgIAAxkBAAIEB2sbwCBM-K4vGkJdn3tuU3vxReMaAAK4I2sbMAPYSB6L3yNDaomJAQADAgADeQADPQQ"
    
    png = await render_piggy_results_async(final_winners, pool_usd, total_tickets)
    if png:
        from aiogram.types import BufferedInputFile
        await message.answer_photo(BufferedInputFile(png, "piggy_results.png"),
                                   caption=f"<b>Тест результатов {escape(period_name)} копилочки (реальные данные)</b>",
                                   parse_mode="HTML")
    else:
        await message.answer("<b>Ошибка: шаблон не загружен</b>", parse_mode="HTML")


def _piggy_pb(pct: float, segments: int = 10) -> str:
    pct = max(0.0, min(100.0, pct))
    seg = 100.0 / segments
    bar = EMOJI['pb_start']
    for i in range(segments - 2):
        f = pct - i * seg
        bar += EMOJI['pb_mid_full'] if f >= seg else \
            EMOJI['pb_mid_half'] if f >= seg / 2 else EMOJI['pb_mid_empty']
    f = pct - (segments - 2) * seg
    bar += EMOJI['pb_end_full'] if f >= seg else \
        EMOJI['pb_end_half'] if f >= seg / 2 else EMOJI['pb_end_empty']
    return bar


_PIGGY_TPL = {}
_PIGGY_REF = (1729, 910)
_PIGGY_COLOR = (226, 255, 240, 255)

# ---------- New Year piggy results (1280x720) ----------
_PIGGY_RESULTS_TPL = {}
_PIGGY_RESULTS_REF = (1280, 720)
_PIGGY_RESULTS_FID = os.getenv("TASKS_PIGGY_RESULTS_FID", "")  # file_id для шаблона 1280x720

# Позиции аватарок (центр X, центр Y, диаметр) — по центрам рамок шаблона
_PIGGY_RESULTS_AVATAR_POS = {
    1: (641, 220, 188),
    2: (358, 267, 160),
    3: (924, 267, 160),
    4: (129, 295, 114),   # по внутреннему кругу рамки чистого шаблона
    5: (1152, 296, 114),  # по внутреннему кругу рамки чистого шаблона
}

# Плашки для каждого места: "name"/"prize" = (центр X, центр Y, шрифт, макс. ширина),
# "tickets" = (центр X, центр Y, шрифт)
_PIGGY_RESULTS_PLACE = {
    1: {"name": (640, 367, 26, 240), "tickets": (640, 424, 30),
        "prize": (651, 484, 29, 240)},
    2: {"name": (361, 384, 22, 190), "tickets": (370, 430, 26),
        "prize": (374, 476, 22, 170)},
    3: {"name": (920, 384, 22, 190), "tickets": (930, 432, 24),
        "prize": (934, 475, 24, 170)},
    4: {"name": (125, 390, 17, 158), "tickets": (127, 429, 22),
        "prize": (140, 471, 19, 130)},
    5: {"name": (1158, 391, 14, 158), "tickets": (1157, 431, 19),
        "prize": (1170, 472, 19, 130)},
}

# Нижняя панель
_PIGGY_RESULTS_BOTTOM = {
    "pool_icon": (198, 560, 76, 72),
    "pool_text": (303, 579, 260, 45),
    "tickets_icon": (705, 548, 92, 76),
    "tickets_text": (824, 579, 265, 45),
}

_PIGGY_RESULTS_TPL_CACHE = {}


async def _piggy_tpl(ucur: str):
    """Получить шаблон копилки (1729x910)."""
    if ucur in _PIGGY_TPL and _PIGGY_TPL[ucur] is not None:
        return _PIGGY_TPL[ucur]
    
    # Локальное имя: piggy_{ucur}.jpg
    local_name = f"piggy_{ucur}"
    fid = PIGGY_FID.get(ucur)
    img = await _load_bg_with_fallback(local_name, fid)
    
    if img is not None and img.width > 0 and img.height > 0:
        _PIGGY_TPL[ucur] = img
    return img


def render_piggy_card(ucur: str, tpl, tickets: int, total_tickets: int,
                      pool_usd: float, end_label: str) -> bytes | None:
    if tpl is None:
        return None
    img = tpl.copy()
    sx, sy = img.width / _PIGGY_REF[0], img.height / _PIGGY_REF[1]
    draw = ImageDraw.Draw(img, "RGBA")

    def _center(txt, cx, cy, size, max_w, bold=True):
        font = _fit_font(draw, txt, size, max_w, bold)
        bb = draw.textbbox((0, 0), txt, font=font)
        draw.text((cx - (bb[2] - bb[0]) / 2, cy - (bb[3] - bb[1]) / 2 - bb[1]),
                  txt, font=font, fill=_PIGGY_COLOR)

    _center(str(tickets), (793 + (7 + 4 if ucur == "stars" else 2)) * sx,
            396 * sy, 64, 505 * sx)
    if ucur == "stars":
        v = _floor_stars(pool_usd / USD_PER_STAR)
        ptxt = f"{v:.2f}"
        pfont = _fit_font(draw, ptxt, 30, 255 * sx)
        bb = draw.textbbox((0, 0), ptxt, font=pfont)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        isz = int(30 * sx)
        gap = 6 * sx
        px = 409 * sx - (tw + gap + isz) / 2
        py = (728 + 10 + 3) * sy - th / 2 - bb[1]
        draw.text((px, py), ptxt, font=pfont, fill=_PIGGY_COLOR)
        ic = _stars_icon()
        if ic is not None:
            _paste_icon(img, ic, px + tw + gap,
                        py + th / 2 - isz / 2 + (7 + 7 - 2) * sy, isz)
    else:
        _center(fmt_compact(pool_usd, ucur), 409 * sx, 728 * sy, 30, 255 * sx)
    _center(end_label, 950 * sx, (730 + (8 + 2) if ucur == "stars" else 730) * sy,
            30, 232 * sx)

    # Всего билетов — только число, без надписи, правее на 337px (230+90+17)
    nfont = _fit_font(draw, str(total_tickets), 34, 400 * sx, bold=False)
    nx = (543 + 337) * sx
    ny = (499 + (12 + 5 if ucur == "stars" else 0)) * sy
    bb = draw.textbbox((0, 0), str(total_tickets), font=nfont)
    draw.text((nx - (bb[2] - bb[0]) / 2, ny - (bb[3] - bb[1]) / 2 - bb[1]),
              str(total_tickets), font=nfont, fill=_PIGGY_COLOR)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=85)
    return buf.getvalue()


async def _piggy_results_tpl() -> Image.Image | None:
    """Получить шаблон результатов Новогодней копилочки (1280x720)."""
    if "results" in _PIGGY_RESULTS_TPL_CACHE:
        return _PIGGY_RESULTS_TPL_CACHE["results"]
    
    # Локальное имя: piggy_results.jpg
    local_name = "piggy_results"
    fid = _PIGGY_RESULTS_FID
    if not fid:
        return None
    
    img = await _load_bg_with_fallback(local_name, fid)
    
    _PIGGY_RESULTS_TPL_CACHE["results"] = img
    return img


def _fit_text_in_box(draw: ImageDraw.Draw, text: str, box_w: float, box_h: float,
                     max_size: int = 48, min_size: int = 12, bold: bool = True) -> tuple:
    """Подбирает шрифт и обрезает текст, чтобы он влез в бокс."""
    text = str(text)
    size = max_size
    while size > min_size:
        font = _font(size, bold)
        tw = draw.textlength(text, font=font)
        # проверяем высоту через bbox
        bb = draw.textbbox((0, 0), text, font=font)
        th = bb[3] - bb[1]
        if tw <= box_w and th <= box_h:
            return font, text
        size -= 1
    # если не влезло даже на min_size — проверяем и обрезаем только при необходимости
    font = _font(min_size, bold)
    bb = draw.textbbox((0, 0), text, font=font)
    if draw.textlength(text, font=font) <= box_w and bb[3] - bb[1] <= box_h:
        return font, text
    while len(text) > 1 and draw.textlength(text + "…", font=font) > box_w:
        text = text[:-1]
    text += "…"
    return font, text


def _circle_avatar(raw, size: int, letter: str, accent_color) -> Image.Image:
    """Создать круглый аватар из raw байтов или с буквой."""
    if raw:
        try:
            im = Image.open(io.BytesIO(raw)).convert("RGBA").resize((size, size))
        except Exception:
            raw = None
    if not raw:
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((0, 0, size - 1, size - 1), fill=accent_color)
        f = _font(int(size * 0.45))
        bb = d.textbbox((0, 0), letter, font=f)
        d.text(((size - (bb[2] - bb[0])) / 2, (size - (bb[3] - bb[1])) / 2 - bb[1]),
               letter, font=f, fill=(255, 255, 255, 255))
    # Маска
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


async def render_piggy_results(
    winners: list,  # [(place, user_id, tickets, amount_usd, username, full_name, currency), ...]
    pool_usd: float,
    total_tickets: int,
) -> bytes | None:
    """
    Рендер результатов Новогодней копилочки на шаблоне 1280x720.
    
    winners: список кортежей (place, user_id, tickets, amount_usd, username, full_name, currency)
    pool_usd: общий призовой фонд в USD
    total_tickets: общее количество билетов
    """
    tpl = _PIGGY_RESULTS_TPL_CACHE.get("results")
    if tpl is None:
        return None
    
    # Валюта копилочки (берём у первого победителя, обычно все одинаковые)
    piggy_currency = "usdt"
    if winners:
        piggy_currency = winners[0][6] if len(winners[0]) > 6 else "usdt"
    
    # Загружаем аватарки для всех победителей
    winner_avatars = {}
    for w in winners:
        uid = w[1]
        avatar_raw, _ = await _avatar(uid)
        winner_avatars[uid] = avatar_raw
    
    img = tpl.copy()
    sx, sy = img.width / _PIGGY_RESULTS_REF[0], img.height / _PIGGY_RESULTS_REF[1]
    draw = ImageDraw.Draw(img, "RGBA")
    
    white = (255, 255, 255, 255)
    gold = (255, 215, 0, 255)
    green = (0, 180, 0, 255)
    
    # 1. Аватарки и плашки для 5 мест
    for place in range(1, 6):
        winner = next((w for w in winners if w[0] == place), None)
        
        # Аватарка
        cx, cy, diam = _PIGGY_RESULTS_AVATAR_POS[place]
        av_size = int(diam * min(sx, sy))
        ax = int(cx * sx - av_size / 2)
        ay = int(cy * sy - av_size / 2)
        
        if winner:
            _, uid, _, _, username, full_name, currency = winner
            letter = (full_name or username or f"U{uid}")[:1].upper()
            accent = gold if place == 1 else (100, 200, 255, 255)
            # Используем реальную аватарку если есть
            avatar_raw = winner_avatars.get(uid)
            ava = _circle_avatar(avatar_raw, av_size, letter, accent)
            img.paste(ava, (ax, ay), ava)
        
        if winner:
            _, uid, tickets, amt_usd, username, full_name, currency = winner
            
            # Имя — используем _normalize_name_for_renders для проверки глифов
            raw_name = full_name or username or ""
            name = _normalize_name_for_renders(raw_name)
            cx, cy, fsize, max_w = _PIGGY_RESULTS_PLACE[place]["name"]
            font, txt = _fit_text_in_box(draw, name, max_w * sx, fsize * 2 * sy,
                                         max_size=fsize, min_size=fsize)
            bb = draw.textbbox((0, 0), txt, font=font)
            draw.text((cx * sx - (bb[2] - bb[0]) / 2 - bb[0],
                       cy * sy - (bb[3] - bb[1]) / 2 - bb[1]),
                      txt, font=font, fill=white)

            # Билеты
            cx, cy, fsize = _PIGGY_RESULTS_PLACE[place]["tickets"]
            font, txt = _fit_text_in_box(draw, tickets, max_w * sx, fsize * 2 * sy,
                                         max_size=fsize, min_size=12)
            bb = draw.textbbox((0, 0), txt, font=font)
            draw.text((cx * sx - (bb[2] - bb[0]) / 2 - bb[0],
                       cy * sy - (bb[3] - bb[1]) / 2 - bb[1]),
                      txt, font=font, fill=white)

            # Выигрыш (число + знак) целиком по центру плашки
            cx, cy, fsize, max_w = _PIGGY_RESULTS_PLACE[place]["prize"]
            gap = int(8 * sx)
            ic = _stars_icon() if currency == "stars" else None
            if currency == "stars":
                prize_num_str = f"{_floor_stars(amt_usd / USD_PER_STAR):.2f}"
                usd_font = None
            else:
                prize_num_str = f"{_floor_usd(amt_usd):.2f}"
                usd_font = _font(fsize, bold=True)
            while True:
                font, txt = _fit_text_in_box(draw, prize_num_str, max_w * sx, fsize * 2 * sy,
                                             max_size=fsize, min_size=12)
                fsize = font.size
                unit_w = (fsize + gap) if ic is not None else (
                    draw.textlength("$", font=usd_font) + gap if usd_font else 0)
                if fsize <= 12 or draw.textlength(txt, font=font) + unit_w <= max_w * sx:
                    break
                fsize -= 1
            if currency != "stars":
                usd_font = _font(fsize, bold=True)
            bb = draw.textbbox((0, 0), txt, font=font)
            tx = cx * sx - (draw.textlength(txt, font=font) + unit_w) / 2
            ty = cy * sy - (bb[3] - bb[1]) / 2 - bb[1]
            draw.text((tx, ty), txt, font=font, fill=white)
            if ic is not None:
                isz = fsize
                _paste_icon(img, ic, tx + bb[2] - bb[0] + gap,
                            ty + bb[1] + (bb[3] - bb[1]) / 2 - isz / 2, isz)
            elif usd_font:
                # $ в одну строку с числом: "666$"
                usd_str = f"{txt}$"
                bb2 = draw.textbbox((0, 0), usd_str, font=usd_font)
                draw.text((tx, ty), usd_str, font=usd_font, fill=white)
    
    # 2. Нижняя панель: только цифры призового фонда и билетов
    # Призовой фонд: "15.00$ / 1000.00 ⭐" — USD и ⭐ одинакового размера (31), "/" тоже 31
    pool_val_usd = _floor_usd(pool_usd)
    pool_val_stars = _floor_stars(pool_usd / USD_PER_STAR)
    
    bx, by, bw, bh = _PIGGY_RESULTS_BOTTOM["pool_text"]
    # Сдвигаем ниже на 26px, правее на 46px для центрирования под заголовком X=439 (было 52, -6)
    by += 26
    bx += 38
    
    pool_font_size = 31
    usd_str = f"{pool_val_usd:.2f}$"
    font_usd, txt_usd = _fit_text_in_box(draw, usd_str, bw * sx, bh * sy, max_size=pool_font_size, min_size=14)
    bb_usd = draw.textbbox((0, 0), txt_usd, font=font_usd)
    draw.text((bx * sx, by * sy + (bh * sy - (bb_usd[3] - bb_usd[1])) / 2 - bb_usd[1]),
              txt_usd, font=font_usd, fill=white)
    
    # Разделитель "/" — тот же размер
    slash_str = "/"
    font_slash, txt_slash = _fit_text_in_box(draw, slash_str, bw * sx, bh * sy, max_size=pool_font_size, min_size=14)
    bb_slash = draw.textbbox((0, 0), txt_slash, font=font_slash)
    draw.text((bx * sx + bb_usd[2] - bb_usd[0] + int(10 * sx), by * sy + (bh * sy - (bb_slash[3] - bb_slash[1])) / 2 - bb_slash[1]),
              txt_slash, font=font_slash, fill=white)
    
    stars_str = f"{pool_val_stars:.2f}".replace(",", " ")
    font_stars, txt_stars = _fit_text_in_box(draw, stars_str, bw * sx, bh * sy, max_size=pool_font_size, min_size=14)
    bb_stars = draw.textbbox((0, 0), txt_stars, font=font_stars)
    # Смещаем группу значений с учетом разделителя
    draw.text((bx * sx + bb_usd[2] - bb_usd[0] + bb_slash[2] - bb_slash[0] + int(15 * sx),
               by * sy + (bh * sy - (bb_stars[3] - bb_stars[1])) / 2 - bb_stars[1]),
              txt_stars, font=font_stars, fill=white)
    ic = _stars_icon()
    if ic is not None:
        isz = int(30 * sy)
        ix = bx * sx + bb_usd[2] - bb_usd[0] + bb_slash[2] - bb_slash[0] + int(15 * sx) + bb_stars[2] - bb_stars[0] + int(6 * sx)
        # звезда по вертикальному центру числа
        iy = by * sy + bh * sy / 2 - isz / 2
        _paste_icon(img, ic, ix, iy, isz)
    
    # 3. Всего билетов: только число (для stars — без надписи, сдвинуто правее на 13px, ниже на 5px)
    tickets_str = f"{total_tickets:,}".replace(",", " ")
    bx, by, bw, bh = _PIGGY_RESULTS_BOTTOM["tickets_text"]
    by += 28  # ниже на 28px (было 23 + 5)
    if piggy_currency == "stars":
        # Размер как у призового фонда (29), правее на 13px (117+13=130) -> левее на 4 = 126 + 7 = 133
        font, txt = _fit_text_in_box(draw, tickets_str, bw * sx, bh * sy, max_size=29, min_size=14)
        bb = draw.textbbox((0, 0), txt, font=font)
        draw.text((bx * sx + 133, by * sy + (bh * sy - (bb[3] - bb[1])) / 2 - bb[1]),
                  txt, font=font, fill=white)
    else:
        # Размер больше призового фонда на 7 (29+7=36), правее на 5px (104+13=117) + 70 = 187 + 7 = 194
        font, txt = _fit_text_in_box(draw, tickets_str, bw * sx, bh * sy, max_size=36, min_size=14)
        bb = draw.textbbox((0, 0), txt, font=font)
        draw.text((bx * sx + 194, by * sy + (bh * sy - (bb[3] - bb[1])) / 2 - bb[1]),
                  txt, font=font, fill=white)
    
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=85)
    return buf.getvalue()


async def render_piggy_results_async(
    winners: list,
    pool_usd: float,
    total_tickets: int,
) -> bytes | None:
    """Асинхронная версия с загрузкой шаблона."""
    tpl = await _piggy_results_tpl()
    if tpl is None:
        return None
    _PIGGY_RESULTS_TPL_CACHE["results"] = tpl
    return await render_piggy_results(winners, pool_usd, total_tickets)


_LAST_EDIT = {}


def _kb_sig(kb) -> str:
    try:
        parts = []
        for row in kb.inline_keyboard:
            for b in row:
                parts.append((b.text, b.callback_data, b.url, b.style))
        return repr(parts)
    except Exception:
        return ""


def _edit_sig(html: str, png: bytes | None, kb) -> str:
    import hashlib
    h = hashlib.md5()
    h.update((html or "").encode())
    h.update(_kb_sig(kb).encode())
    if png:
        h.update(hashlib.md5(png).digest())
    return h.hexdigest()


async def _edit_or_resend(callback: CallbackQuery, text: str, reply_markup=None, png: bytes = None, media_id: str = None) -> bool:
    """Try to edit message first, if fails - delete and send new."""
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    sig = _edit_sig(text, png, reply_markup)
    if _LAST_EDIT.get(msg_id) == sig:
        return True
    try:
        if png and media_id:
            import hashlib
            fkey = f"fid:{media_id}:{hashlib.md5(png).hexdigest()}"
            fid = await _fid_get(fkey)
            media = InputMediaPhoto(media=fid or BufferedInputFile(png, "image.jpg"))
            await bot.edit_message_text(
                chat_id=chat_id, message_id=msg_id,
                rich_message=InputRichMessage(
                    html=_rh(text),
                    media=[InputRichMessageMedia(id=media_id, media=media)]),
                reply_markup=reply_markup)
        else:
            await bot.edit_message_text(
                chat_id=chat_id, message_id=msg_id,
                rich_message=InputRichMessage(html=_rh(text)),
                reply_markup=reply_markup)
        _LAST_EDIT[msg_id] = sig
        return True
    except Exception as e:
        print(f"edit failed: {e}")
        try:
            await bot.delete_message(chat_id, msg_id)
        except Exception:
            pass
        try:
            if png and media_id:
                media = InputMediaPhoto(media=BufferedInputFile(png, "image.jpg"))
                await bot.send_rich_message(chat_id, InputRichMessage(html=_rh(text), media=[InputRichMessageMedia(id=media_id, media=media)]), reply_markup=reply_markup)
            else:
                await bot.send_rich_message(chat_id, InputRichMessage(html=_rh(text)), reply_markup=reply_markup)
        except Exception as e2:
            print(f"resend failed: {e2}")
        return False


async def _edit_rich_photo(callback: CallbackQuery, html: str, png: bytes,
                          media_id: str, kb, plain: str = ""):
    import hashlib
    fkey = f"fid:{media_id}:{hashlib.md5(png).hexdigest()}"
    fid = await _fid_get(fkey)
    media = InputMediaPhoto(media=fid or BufferedInputFile(png, "piggy.png"))
    await _edit_or_resend(callback, html, kb, png, media_id)


async def _render_piggy(callback: CallbackQuery):
    _t0 = time.time()
    uid = callback.from_user.id
    user, ev = await asyncio.gather(get_user(uid), _piggy_current())
    user = user or {}
    ucur = user.get("currency") or "usdt"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Победители", callback_data="piggy_w",
                              icon_custom_emoji_id="5348375383316146088")],
        [InlineKeyboardButton(text="Назад", callback_data="back",
                              icon_custom_emoji_id="5258236805890710909")],
    ])
    if not ev:
        html = (f"<h1>{EMOJI['piggy']} Копилка</h1>\n"
                "<b>Сейчас копилка не проводится — загляните в следующем месяце.</b>")
        await _rich_edit(callback, html, kb)
        _answer_soon(callback)
        return
    now = int(time.time())
    pct = (now - ev[4]) / max(1, ev[5] - ev[4]) * 100
    left = max(0, ev[5] - now)
    left_str = (f"{left // 86400}д {(left % 86400) // 3600}ч "
                f"{(left % 3600) // 60}м")
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT COALESCE(SUM(CASE WHEN user_id=? THEN 1 ELSE 0 END),0), COUNT(*) "
            "FROM piggy_contrib WHERE event_id=? AND clawed=0", (uid, ev[0]))
        tickets, total_tickets = (await cur.fetchone())
    chance = min(100.0, tickets / max(1, total_tickets) * 500) if tickets else 0.0
    chance_str = f"{chance:.1f}".rstrip("0").rstrip(".") or "0"
    end_label = time.strftime("%d.%m.%y", time.gmtime(ev[5]))
    # Процент в фонд: 20% для новогодней (декабрь), 10% для остальных
    # Месяц из ev[3] = "2026-12"
    m = int(ev[3][5:7])
    piggy_share_pct = int(_piggy_share(m) * 100)
    details = (
        "<details><summary><b>Условия и подробности</b></summary><br>"
        f"• {piggy_share_pct}% от дохода с каждой подписки идёт в общий фонд<br>"
        "• Билет даётся за каждую подписку — вашу и рефералов<br>"
        "• Чем больше рефералов — тем больше билетов<br>"
        "• 5 призовых мест: 50% / 20% / 15% / 10% / 5% фонда<br>"
        "• Отписка во время холда сжигает билет и вклад<br>"
        "• Итоги подводятся в 23:59 UTC последнего дня периода<br>"
        "• Призы начисляются на баланс сразу после итогов"
        "</details>")
    period_name_lower = ev[2].lower()
    # Правильные даты периода из месяца (ev[3] = "2026-12"), а не из БД
    y, m = int(ev[3][:4]), int(ev[3][5:7])
    import calendar
    start_ts = calendar.timegm((y, m, 1, 0, 0, 0))
    end_ts = calendar.timegm((y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1, 0, 0, 0)) - 1
    start_date = time.strftime("%d.%m.%y", time.gmtime(start_ts))
    end_date = time.strftime("%d.%m.%y", time.gmtime(end_ts))
    period_range = f"{start_date} — {end_date}"
    # Премиум эмодзи для номеров мест (1-9, 10=1+0) — как в топе игроков
    keycap_ids = ("5244512332385639127", "5244495517588676803",
                  "5242722464894574225", "5242361339749369334",
                  "5244704540762073003", "5242291220113287594",
                  "5242413175709656965", "5242338318724653609",
                  "5244593309699040788")
    zero = '<tg-emoji emoji-id="5242611976860886093">0⃣</tg-emoji>'
    keycap_fb = ["1⃣", "2⃣", "3⃣", "4⃣", "5⃣", "6⃣", "7⃣", "8⃣", "9⃣"]
    place_emoji = [f'<tg-emoji emoji-id="{i}">{keycap_fb[n]}</tg-emoji>'
                   for n, i in enumerate(keycap_ids)]

    def _keycap(place: int) -> str:
        if place <= 9:
            return place_emoji[place - 1]
        return f'<tg-emoji emoji-id="5244512332385639127">1⃣</tg-emoji>{zero}'

    # Сплиты призовых мест — с премиум эмодзи номеров и словом "Место"
    splits = "<br>".join(
        f"{_keycap(i+1)} Место — {int(pc * 100)}% • {fmt_rich(ev[6] * pc, ucur)}"
        for i, (_, pc) in enumerate(PIGGY_PRIZES))
    # Прогресс-бар через EMOJI dict
    # period_name_lower - первая буква заглавная (так как первое слово в заголовке)
    period_name_cap = _piggy_nominative(period_name_lower[0].upper() + period_name_lower[1:])
    body = (f"<h1>{EMOJI['piggy']} {escape(period_name_cap)}</h1><br>"
            f"{EMOJI['gem']} <b>Призовой фонд: {fmt_rich(ev[6], ucur)}</b>"
            f"<h1><blockquote>{_piggy_pb(pct)} {EMOJI['check']}</blockquote></h1>"
            f"<b>{EMOJI['clock']} Итоги через {left_str}</b><br><br>"
            f"{EMOJI['sparkles']} <b>Ваших билетов: {tickets} из {total_tickets}</b><br>"
            f"{EMOJI['growth']} <b>Шанс на выигрыш: ≈ {chance_str}%</b><br><br>"
            f"<b>{splits}</b><br>{details}")
    tpl = await _piggy_tpl(ucur)
    png = (render_piggy_card(ucur, tpl, tickets, total_tickets, ev[6], end_label)
           if tpl else None)
    if png:
        await _edit_rich_photo(
            callback, f'<img src="tg://photo?id=piggy"/>{body}',
            png, "piggy", kb, _plain(body))
    else:
        await _rich_edit(callback, body, kb)
    _answer_soon(callback)


async def _render_piggy_winners(callback: CallbackQuery, idx: int = 0):
    async with connect_db() as db:
        cur = await db.execute(
            f"SELECT {_PIGGY_COLS}, results_fid FROM piggy_events "
            "WHERE status='finished' ORDER BY finished_at DESC")
        evs = await cur.fetchall()
    kb_back = [InlineKeyboardButton(text="Назад", callback_data="piggy",
                                    icon_custom_emoji_id="5258236805890710909")]
    if not evs:
        html = (f"<h1>{EMOJI['trophy']} Победители</h1>\n"
                "<b>Итоги ещё не подводились.</b>")
        await _rich_edit(callback, html,
                         InlineKeyboardMarkup(inline_keyboard=[kb_back]))
        _answer_soon(callback)
        return
    idx %= len(evs)
    ev = evs[idx]
    results_fid = ev[-1] if len(evs[0]) > len(_PIGGY_COLS.split(',')) else ""
    y, m = int(ev[3][:4]), int(ev[3][5:7])
    label = f"{_MONTHS_RU[m - 1]} • {y}"
    # Правильные даты периода из месяца (ev[3] = "2026-12"), а не из БД
    import calendar
    start_ts = calendar.timegm((y, m, 1, 0, 0, 0))
    end_ts = calendar.timegm((y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1, 0, 0, 0)) - 1
    start_date = time.strftime("%d.%m.%y", time.gmtime(start_ts))
    end_date = time.strftime("%d.%m.%y", time.gmtime(end_ts))
    period_range = f"{start_date} — {end_date}"
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT place, user_id, tickets, amount_usd FROM piggy_winners "
            "WHERE event_id=? ORDER BY place", (ev[0],))
        winners = await cur.fetchall()
        ids = [w[1] for w in winners]
        names = {}
        curs = {}
        if ids:
            ph = ",".join("?" * len(ids))
            cur = await db.execute(
                f"SELECT user_id, full_name, username, currency FROM users "
                f"WHERE user_id IN ({ph})", tuple(ids))
            for iud, fn, un, uc in await cur.fetchall():
                names[iud] = fn or (f"@{un}" if un else str(iud))
                curs[iud] = uc

    # Премиум эмодзи для номеров мест (1-9, 10=1+0) — как в топе игроков
    keycap_ids = ("5244512332385639127", "5244495517588676803",
                  "5242722464894574225", "5242361339749369334",
                  "5244704540762073003", "5242291220113287594",
                  "5242413175709656965", "5242338318724653609",
                  "5244593309699040788")
    zero = '<tg-emoji emoji-id="5242611976860886093">0⃣</tg-emoji>'
    keycap_fb = ["1⃣", "2⃣", "3⃣", "4⃣", "5⃣", "6⃣", "7⃣", "8⃣", "9⃣"]
    place_emoji = [f'<tg-emoji emoji-id="{i}">{keycap_fb[n]}</tg-emoji>'
                   for n, i in enumerate(keycap_ids)]

    def _keycap(place: int) -> str:
        if place <= 9:
            return place_emoji[place - 1]
        return f'<tg-emoji emoji-id="5244512332385639127">1⃣</tg-emoji>{zero}'

    lines = []
    for place, iud, tickets, amt in winners:
        fn, un = names.get(iud, (None, None)) if isinstance(names.get(iud), tuple) else (names.get(iud), None)
        full_name = names.get(iud, str(iud))
        clean_name = _clean_name(full_name)
        clickable_name = f'<a href="tg://user?id={iud}"><b>{escape(clean_name)}</b></a>'
        ucur = curs.get(iud, "usdt")
        if ucur == "stars":
            amt_val = _floor_stars(amt / USD_PER_STAR)
            disp = f"{amt_val:.2f} {E_STAR}"
        else:
            amt_val = _floor_usd(amt)
            disp = f"{amt_val:.2f} {E_USDT}"
        lines.append(f"{_keycap(place)} {clickable_name} — <b>{disp}</b> · <b>{tickets} билетов</b>")
    # period_name в родительном падеже (Новогодней, Зимней и т.д.)
    # В "Победители новогодней копилочки:" - "новогодней" с малой буквы (не первое слово)
    period_for_title = ev[2].lower()
    html = (f'<img src="tg://photo?id=piggy_result"/>'
            f"<h1>{EMOJI['trophy']} Победители</h1><br>"
            f"<blockquote>{EMOJI['clock']} <b>{period_range}</b></blockquote><br>"
            f'{EMOJI["profile"]} <b>Победители {period_for_title} копилочки:</b>'
            f'<blockquote>'
            + ("<br>".join(lines) if lines else "<b>Победителей нет</b>")
            + f'</blockquote>')
    rows = []
    if len(evs) > 1:
        rows.append([
            InlineKeyboardButton(text="‹", callback_data=f"piggy_wn_{(idx - 1) % len(evs)}"),
            InlineKeyboardButton(text=f"{idx + 1} / {len(evs)}",
                                 callback_data="piggy_wn_info"),
            InlineKeyboardButton(text="›", callback_data=f"piggy_wn_{(idx + 1) % len(evs)}"),
        ])
    rows.append(kb_back)
    
    # Send rich message with photo if fid exists
    if results_fid:
        from aiogram.types import InputMediaPhoto, InputRichMessageMedia
        media = [InputRichMessageMedia(id="piggy_result", media=InputMediaPhoto(media=results_fid))]
        await _rich_edit(callback, html, InlineKeyboardMarkup(inline_keyboard=rows), media)
    else:
        await _rich_edit(callback, html, InlineKeyboardMarkup(inline_keyboard=rows))
    _answer_soon(callback)


async def _rich_edit(callback: CallbackQuery, html: str, kb, media=None):
    try:
        await bot.edit_message_text(
            chat_id=callback.message.chat.id,
            message_id=callback.message.message_id,
            rich_message=InputRichMessage(html=_rh(html), media=media or []), reply_markup=kb)
        _LAST_EDIT.pop(callback.message.message_id, None)
    except Exception:
        await callback.message.answer(_plain(html), reply_markup=kb)


async def _credit_sub(uid: int, source: str, url: str, revenue: float,
                      ext_id: str = "") -> None:
    share = await _share_usd(source, url, revenue, ext_id)
    if share <= 0:
        return
    now = int(time.time())
    instant = _is_instant_url(url)
    status = "released" if instant else "held"
    release_at = None if instant else now + _hold_seconds(source)
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT 1 FROM credits WHERE user_id=? AND url=? AND kind='task' "
            "AND status != 'clawed' LIMIT 1", (uid, url))
        if await cur.fetchone():
            return
        chain = []
        cur = await db.execute("SELECT referrer_id FROM users WHERE user_id=?", (uid,))
        row = await cur.fetchone()
        cur_uid = row[0] if row else None
        for lvl in (1, 2, 3):
            if not cur_uid:
                break
            cur = await db.execute("SELECT referrer_id FROM users WHERE user_id=?", (cur_uid,))
            row = await cur.fetchone()
            if not row:
                break
            chain.append((lvl, cur_uid))
            cur_uid = row[0]
        await db.execute(
            "INSERT INTO credits (user_id, amount_usd, kind, level, url, status, release_at, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (uid, share, "task", 0, url, status, release_at, now))
        if instant:
            await db.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (share, uid))
        else:
            await db.execute("UPDATE users SET held_balance = held_balance + ? WHERE user_id=?", (share, uid))
        piggy = [(uid, share, "task")]
        for lvl, rid in chain:
            amt = share * REF_PCTS[lvl]
            await db.execute(
                "INSERT INTO credits (user_id, amount_usd, kind, level, url, from_user_id, "
                "status, release_at, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (rid, amt, "ref", lvl, url, uid, status, release_at, now))
            piggy.append((rid, amt, "ref"))
            if instant:
                await db.execute("UPDATE users SET ref_balance = ref_balance + ? WHERE user_id=?", (amt, rid))
            else:
                await db.execute("UPDATE users SET ref_held = ref_held + ? WHERE user_id=?", (amt, rid))
        await db.commit()
    for pid, pamt, pkind in piggy:
        await _piggy_add(pid, url, pamt, pkind)


async def _claw_sub(uid: int, source: str, url: str) -> None:
    if not await _verify_still_unsub(source, uid, url):
        return
    async with connect_db() as db:
        cur = await db.execute(
            "SELECT id, amount_usd, status, created_at FROM credits "
            "WHERE user_id=? AND url=? AND kind='task' AND status != 'clawed' "
            "ORDER BY id DESC LIMIT 1", (uid, url))
        t = await cur.fetchone()
        if not t:
            return
        tid, tamt, tstatus, tcreated = t
        if tstatus != "held":
            # Холд прошёл без отписки — reward уже заработан, не отбираем.
            return
        cur = await db.execute(
            "SELECT id, user_id, amount_usd, status FROM credits "
            "WHERE kind='ref' AND from_user_id=? AND url=? AND created_at=? AND status != 'clawed'",
            (uid, url, tcreated))
        refs = await cur.fetchall()
        await db.execute("UPDATE credits SET status='clawed' WHERE id=?", (tid,))
        if tstatus == "held":
            await db.execute("UPDATE users SET held_balance = MAX(0, held_balance - ?) WHERE user_id=?", (tamt, uid))
        else:
            await db.execute("UPDATE users SET balance = MAX(0, balance - ?) WHERE user_id=?", (tamt, uid))
        for rid, ruid, ramt, rstatus in refs:
            await db.execute("UPDATE credits SET status='clawed' WHERE id=?", (rid,))
            if rstatus == "held":
                await db.execute("UPDATE users SET ref_held = MAX(0, ref_held - ?) WHERE user_id=?", (ramt, ruid))
            else:
                await db.execute("UPDATE users SET ref_balance = MAX(0, ref_balance - ?) WHERE user_id=?", (ramt, ruid))
        await db.commit()
    await _piggy_remove(uid, url)
    for _, ruid, _, _ in refs:
        await _piggy_remove(ruid, url)


async def _learn_reward(source: str, url: str, revenue: float,
                        ext_id: str = "") -> None:
    """Факт revenue из вебхука -> kv lr:{source}:{ext_id|url} (self-learning)."""
    if not revenue or revenue <= 0:
        return
    k = f"lr:{source}:{ext_id or url}"
    avg = revenue
    try:
        async with connect_db() as db:
            cur = await db.execute("SELECT v FROM kv WHERE k=?", (k,))
            row = await cur.fetchone()
            s, c = 0.0, 0
            if row:
                v = str(row[0])
                if "|" in v:
                    ps, pc = v.split("|", 1)
                    s, c = float(ps), int(float(pc))
                else:
                    s, c = float(v), 1
            s += revenue
            c += 1
            avg = s / c
            await db.execute(
                "INSERT INTO kv(k,v) VALUES(?,?) "
                "ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                (k, f"{s}|{c}"))
            await db.commit()
        _LEARNED_RW[k] = (time.time(), avg)
    except Exception as e:
        print(f"learn reward failed {source} {url}: {e}")
    if ext_id or not SP_DB.exists():
        return
    try:
        async with aiosqlite.connect(SP_DB) as db:
            await db.execute(
                "UPDATE sponsors SET reward=? WHERE source=? AND url=?",
                (avg, source, url))
            await db.commit()
    except Exception as e:
        print(f"learn reward db failed {source} {url}: {e}")


async def _ledger_pass() -> None:
    new_cursor = None
    if SP_DB.exists():
        try:
            async with connect_db() as db:
                cur = await db.execute("SELECT v FROM kv WHERE k='event_cursor'")
                row = await cur.fetchone()
                cursor = int(row[0]) if row else 0
            async with aiosqlite.connect(SP_DB) as db:
                cur = await db.execute(
                    "SELECT id, sponsor_id, source, user_id, url, action, revenue "
                    "FROM subscription_events "
                    "WHERE bot_name='tasks' AND id > ? ORDER BY id", (cursor,))
                events = await cur.fetchall()
                cur = await db.execute("SELECT id, ext_id FROM sponsors")
                ext_map = {r[0]: str(r[1] or "") for r in await cur.fetchall()}
            new_cursor = cursor
            for eid, sid, source, uid, url, action, revenue in events:
                ext = ext_map.get(sid, "")
                try:
                    if action == "subscribed":
                        if source == "linkni":
                            # linkni начисляется через billable_events (streak-дедуп);
                            # события в sponsors.db — только для статистики.
                            new_cursor = eid
                            continue
                        await _learn_reward(source, url, revenue or 0.0, ext)
                        await _credit_sub(uid, source, url, revenue or 0.0,
                                          ext_id=ext)
                    elif action == "unsubscribed":
                        await _claw_sub(uid, source, url)
                    new_cursor = eid
                except Exception:
                    traceback.print_exc()
                    break
            if new_cursor != cursor:
                async with connect_db() as db:
                    await db.execute(
                        "INSERT INTO kv(k,v) VALUES('event_cursor',?) "
                        "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (str(new_cursor),))
                    await db.commit()
        except Exception:
            traceback.print_exc()
    now = int(time.time())
    try:
        async with connect_db() as db:
            cur = await db.execute(
                "SELECT id, user_id, amount_usd, kind FROM credits "
                "WHERE status='held' AND (release_at IS NULL OR release_at <= ?)", (now,))
            rows = await cur.fetchall()
            for cid, uid, amt, kind in rows:
                await db.execute("UPDATE credits SET status='released' WHERE id=?", (cid,))
                if kind == "ref":
                    await db.execute(
                        "UPDATE users SET ref_held = MAX(0, ref_held - ?), "
                        "ref_balance = ref_balance + ? WHERE user_id=?", (amt, amt, uid))
                else:
                    await db.execute(
                        "UPDATE users SET held_balance = MAX(0, held_balance - ?), "
                        "balance = balance + ? WHERE user_id=?", (amt, amt, uid))
            if rows:
                await db.commit()
    except Exception:
        traceback.print_exc()
    try:
        await _piggy_finalize_due()
    except Exception:
        traceback.print_exc()


async def _ledger_loop() -> None:
    while True:
        try:
            await _ledger_pass()
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(60)


async def main():
    logging.basicConfig(level=logging.INFO)
    await init_db()
    await sponsor_integration.startup()
    asyncio.create_task(_ledger_loop())
    commands = [
        BotCommand(command="start", description="🔄 Перезапустить бота"),
    ]
    try:
        await bot.set_my_commands(commands)
    except Exception as e:
        print(f"set_my_commands error: {e}")
    try:
        await dp.start_polling(bot)
    finally:
        await sponsor_integration.shutdown()


@dp.message(Command("pic_c"))
async def cmd_pic_c(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    await _send_test_withdraw_card(message, "cryptobot", "usdt")


@dp.message(Command("pic_x"))
async def cmd_pic_x(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    await _send_test_withdraw_card(message, "xrocket", "usdt")


@dp.message(Command("pic_s"))
async def cmd_pic_s(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    await _send_test_withdraw_card(message, "stars", "stars")


@dp.message(Command("pic_g"))
async def cmd_pic_g(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    await _send_test_withdraw_card(message, "gifts", "stars")


async def _send_test_withdraw_card(message: Message, tpl_key: str, ucur: str):
    from datetime import datetime
    user_avatar = await _avatar(message.from_user.id)
    bot_avatar = await _avatar(bot.id)
    bot_me = await _bot_me()
    # Тестовые суммы:
    # cryptobot: $0.06, xrocket: $1.74, stars: 100⭐ ($1.50), gifts: 15⭐ ($0.225)
    if tpl_key == "cryptobot":
        amount = 0.06
    elif tpl_key == "xrocket":
        amount = 1.74
    elif tpl_key == "stars":
        amount = 100 * USD_PER_STAR  # 100 stars = $1.50
    elif tpl_key == "gifts":
        amount = 15 * USD_PER_STAR   # 15 stars = $0.225
    else:
        amount = 123.45 if ucur == "usdt" else 5000
    time_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    png = await render_withdraw_card(
        ucur=ucur,
        tpl_key=tpl_key,
        amount_usd=amount,
        time_str=time_str,
        user_avatar_raw=user_avatar[0],
        user_full_name=message.from_user.full_name or "Test User",
        user_username=message.from_user.username or "testuser",
        bot_avatar_raw=bot_avatar[0],
        bot_name=bot_me.first_name or "FLOWLY",
        bot_username=bot_me.username or "FLOWLYrobot"
    )
    if not png:
        await message.answer("<b>Template not found</b>", parse_mode="HTML")
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Заработать так же", url="https://t.me/FLOWLYrobot?start=ref_g3s4yb7u",
                             style="primary", icon_custom_emoji_id="5345827101910016551")
    ]])
    await bot.send_photo(message.chat.id, photo=BufferedInputFile(png, "wd_card.jpg"),
                         reply_markup=kb)


# ========== ADMIN PANEL ==========

async def _get_usd_rub_rate() -> float:
    """Получить актуальный курс USD/RUB."""
    try:
        import aiohttp
        async with aiohttp.ClientSession() as sess:
            async with sess.get("https://www.cbr-xml-daily.ru/daily_json.js", timeout=aiohttp.ClientTimeout(total=5)) as r:
                data = await r.json(content_type=None)
            return float(data["Valute"]["USD"]["Value"])
    except Exception:
        try:
            import aiohttp
            async with aiohttp.ClientSession() as sess:
                async with sess.get("https://open.er-api.com/v6/latest/USD", timeout=aiohttp.ClientTimeout(total=5)) as r:
                    data = await r.json(content_type=None)
                return float(data["rates"]["RUB"])
        except Exception:
            return float(os.getenv("USD_RUB_RATE", "95") or 95)


def _adm_row(label: str, value: str, delta: str = "") -> str:
    label = (label or "").replace("\n", " ")
    val = (value or "").strip().replace("\n", " ")
    if not val:
        return f'<tr><td colspan="2">{label}</td></tr>'
    return f'<tr><td>{label}</td><td align="right"><b>{val}</b>{delta}</td></tr>'


def _adm_sec(title: str, delta: str, rows: list) -> str:
    head = f"<b>{title}</b><br>" if title else ""
    return head + '<table striped compact>' + "".join(r for r in rows if r) + "</table>"


def _clickable_name(user_id: int, full_name: str | None, username: str | None) -> str:
    """Создать кликабельное имя пользователя."""
    name = " ".join(w for w in (full_name or "").split() if not w.startswith("@")) or (username if username else str(user_id))
    clean = escape(name)
    return f'<a href="tg://user?id={user_id}"><b>{clean}</b></a>'


WD_METHOD_NAMES = {
    "stars": "Звёзды (fragment)",
    "gifts": "Подарки",
    "cryptobot": "CryptoBot",
    "xrocket": "xRocket",
}


async def _money_stats() -> dict:
    """Все метрики для админ-дашборда и финансов."""
    usd_rub = await _get_usd_rub_rate()
    now = int(time.time())
    day_ago = now - 86400
    week_ago = now - 604800
    month_ago = now - 2592000

    async with connect_db() as db:
        async def one(q, p=()):
            cur = await db.execute(q, p)
            return (await cur.fetchone())[0] or 0

        total_users = await one("SELECT COUNT(*) FROM users")
        no_currency = await one("SELECT COUNT(*) FROM users WHERE currency IS NULL OR currency = ''")
        usdt_users = await one("SELECT COUNT(*) FROM users WHERE currency = 'usdt'")
        stars_users = await one("SELECT COUNT(*) FROM users WHERE currency = 'stars'")
        new_24h = await one("SELECT COUNT(*) FROM users WHERE created_at >= ?", (day_ago,))

        # Онлайн по last_seen (middleware)
        online_5m = await one("SELECT COUNT(*) FROM users WHERE last_seen >= ?", (now - 300,))
        online_24h = await one("SELECT COUNT(*) FROM users WHERE last_seen >= ?", (day_ago,))
        online_7d = await one("SELECT COUNT(*) FROM users WHERE last_seen >= ?", (week_ago,))
        online_30d = await one("SELECT COUNT(*) FROM users WHERE last_seen >= ?", (month_ago,))

        # Активные — выполнили хотя бы 1 задание
        active_total = await one(
            "SELECT COUNT(DISTINCT user_id) FROM credits WHERE kind='task' AND status != 'clawed'")
        active_24h = await one(
            "SELECT COUNT(DISTINCT user_id) FROM credits WHERE kind='task' AND status != 'clawed' AND created_at >= ?",
            (day_ago,))

        task_earned = await one(
            "SELECT COALESCE(SUM(amount_usd),0) FROM credits WHERE kind='task' AND status != 'clawed'")
        ref_earned = await one(
            "SELECT COALESCE(SUM(amount_usd),0) FROM credits WHERE kind='ref' AND status != 'clawed'")
        piggy_earned = await one(
            "SELECT COALESCE(SUM(amount_usd),0) FROM credits WHERE kind='piggy' AND status != 'clawed'")
        users_earned_usd = await one(
            "SELECT COALESCE(SUM(amount_usd),0) FROM credits WHERE status != 'clawed'")

        total_withdrawn_usd = await one(
            "SELECT COALESCE(SUM(amount_usd),0) FROM withdrawals WHERE status='paid'")
        wd_24h_usd = await one(
            "SELECT COALESCE(SUM(amount_usd),0) FROM withdrawals "
            "WHERE status='paid' AND created_at >= ?", (day_ago,))
        tasks_done = await one(
            "SELECT COUNT(*) FROM credits WHERE kind='task' AND status != 'clawed'")
        tasks_done_24h = await one(
            "SELECT COUNT(*) FROM credits WHERE kind='task' AND status != 'clawed' "
            "AND created_at >= ?", (day_ago,))
        earned_24h_usd = await one(
            "SELECT COALESCE(SUM(amount_usd),0) FROM credits "
            "WHERE status != 'clawed' AND created_at >= ?", (day_ago,))
        pending_wd_usd = await one(
            "SELECT COALESCE(SUM(amount_usd),0) FROM withdrawals WHERE status='pending'")
        pending_wd_cnt = await one(
            "SELECT COUNT(*) FROM withdrawals WHERE status='pending'")

        # Выводы по способам (4 метода)
        wd_by_method = {}
        cur = await db.execute(
            "SELECT method, status, COUNT(*), COALESCE(SUM(amount_usd),0) "
            "FROM withdrawals GROUP BY method, status")
        for m, st, cnt, sm in await cur.fetchall():
            d = wd_by_method.setdefault(m or "", {"paid_n": 0, "paid_usd": 0.0,
                                                  "pend_n": 0, "pend_usd": 0.0})
            if st == "paid":
                d["paid_n"] += cnt
                d["paid_usd"] += sm or 0.0
            elif st == "pending":
                d["pend_n"] += cnt
                d["pend_usd"] += sm or 0.0

        # Обязательства перед юзерами
        held_total = await one(
            "SELECT COALESCE(SUM(held_balance + ref_held),0) FROM users")
        avail_total = await one(
            "SELECT COALESCE(SUM(balance + ref_balance),0) FROM users")

        # Piggy stats
        finished_piggies = await one("SELECT COUNT(*) FROM piggy_events WHERE status='finished'")
        total_piggy_pool = await one("SELECT COALESCE(SUM(pool_usd),0) FROM piggy_events WHERE status='finished'")
        piggy_participants = await one("SELECT COUNT(DISTINCT user_id) FROM piggy_contrib WHERE clawed=0")
        piggy_tickets_total = await one("SELECT COUNT(*) FROM piggy_contrib WHERE clawed=0")

    # Доход владельца — sponsors_earned (API all-time totals, fallback earned_est),
    # в ₽ -> USD. Тот же источник, что в разделе Спонсоры.
    from sponsors_core.stats import sponsors_earned
    revenue_usd = 0.0
    rev_by_src: dict[str, float] = {}
    total_subs = 0
    subs_24h = 0
    try:
        earned_map = await sponsors_earned(sponsor_integration, "tasks")
        for src, rub in earned_map.items():
            if rub and usd_rub:
                rev_by_src[src] = rub / usd_rub
                revenue_usd += rub / usd_rub
    except Exception as e:
        print(f"owner revenue calc failed: {e}")
    try:
        from sponsors_core import db as sdb
        async with aiosqlite.connect(sdb.DB_PATH) as sdb_conn:
            cur = await sdb_conn.execute(
                "SELECT COUNT(*) FROM subscription_events "
                "WHERE bot_name='tasks' AND action='subscribed'")
            total_subs = (await cur.fetchone())[0] or 0
            cur = await sdb_conn.execute(
                "SELECT COUNT(*) FROM subscription_events "
                "WHERE bot_name='tasks' AND action='subscribed' "
                "AND created_at >= datetime('now','-1 day')")
            subs_24h = (await cur.fetchone())[0] or 0
    except Exception as e:
        print(f"subs count failed: {e}")

    # Прибыль = доход от сервисов − реально выплаченные выводы.
    # Pending-заявки — ещё не выплаты, показываются отдельной строкой.
    profit_usd = revenue_usd - total_withdrawn_usd
    profit_rub = profit_usd * usd_rub

    return {
        "usd_rub": usd_rub, "now": now,
        "total_users": total_users, "new_24h": new_24h, "total_subs": total_subs,
        "subs_24h": subs_24h,
        "tasks_done": tasks_done, "tasks_done_24h": tasks_done_24h,
        "earned_24h_usd": earned_24h_usd,
        "wd_24h_usd": wd_24h_usd,
        "users_earned_usd": users_earned_usd,
        "total_withdrawn_usd": total_withdrawn_usd,
        "pending_wd_usd": pending_wd_usd, "pending_wd_cnt": pending_wd_cnt,
        "revenue_usd": revenue_usd, "rev_by_src": rev_by_src,
        "task_earned": task_earned, "ref_earned": ref_earned,
        "piggy_earned": piggy_earned, "wd_by_method": wd_by_method,
        "profit_usd": profit_usd, "profit_rub": profit_rub,
    }


def _dash_header(s: dict) -> str:
    return (
        '<img src="tg://photo?id=adm"/><br>'
        f'<h1>{EMOJI["chart"]} FLOWLY Admin Dashboard</h1><br>'
        f'<blockquote><b>{EMOJI["note"]} Курс: 1$ = {s["usd_rub"]:.2f}₽ | {EMOJI["clock"]} {time.strftime("%d.%m.%Y %H:%M", time.localtime(s["now"]))}</b></blockquote><br>'
    )


def _dash_html(s: dict) -> str:
    rows = [
        _adm_row(f"<b>{EMOJI['user']} Всего пользователей</b>", f"{s['total_users']:,}"),
        _adm_row(f"<b>{EMOJI['group']} Всего подписок</b>", f"{s['total_subs']:,}"),
        _adm_row(f"<b>{EMOJI['money']} Заработано юзерами</b>", f"${s['users_earned_usd']:,.2f}"),
        _adm_row(f"<b>{EMOJI['card']} Выплачено юзерам</b>", f"${s['total_withdrawn_usd']:,.2f}"),
        _adm_row(f"<b>{EMOJI['growth']} Прибыль админа</b>", f"${s['profit_usd']:,.2f} ({s['profit_rub']:,.0f}₽)"),
    ]
    return _dash_header(s) + f'<table striped compact>' + "".join(rows) + '</table>'


async def _admin_dash() -> tuple[dict, InlineKeyboardMarkup]:
    """Главный админ-дашборд — только ключевые метрики (PIL-карточка)."""
    s = await _money_stats()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Пользователи", callback_data="admin_users", icon_custom_emoji_id="5348085180965888383"),
            InlineKeyboardButton(text="Рефералка", callback_data="admin_refs", icon_custom_emoji_id="5345899231590789685"),
        ],
        [
            InlineKeyboardButton(text="Спонсоры", callback_data="admin_sponsors", icon_custom_emoji_id="5346047231868842344"),
            InlineKeyboardButton(text="Задания", callback_data="admin_tasks", icon_custom_emoji_id="5346207434148980520"),
        ],
        [
            InlineKeyboardButton(text="Финансы", callback_data="admin_finance", icon_custom_emoji_id="5346047231868842344"),
            InlineKeyboardButton(text="Реклама", callback_data="admin_ads", icon_custom_emoji_id="5348375383316146088"),
        ],
        [
            InlineKeyboardButton(text="Копилка", callback_data="admin_piggy", icon_custom_emoji_id="5345916304085790027"),
            InlineKeyboardButton(text="Топы", callback_data="admin_tops", icon_custom_emoji_id="5348375383316146088"),
        ],
        [
            InlineKeyboardButton(text="Аудит действий", callback_data="admin_audit_0", icon_custom_emoji_id="5348473175426508545"),
            InlineKeyboardButton(text="Модерация", callback_data="admin_moderation", icon_custom_emoji_id="5348568648254529148"),
        ],
        [
            InlineKeyboardButton(text="Обновить", callback_data="admin_stats_main", icon_custom_emoji_id="5348235921433080508"),
        ],
    ])
    return s, kb


async def _admin_finance() -> tuple[str, InlineKeyboardMarkup]:
    """Детальная финансовая статистика."""
    s = await _money_stats()
    rev_by_src = s["rev_by_src"]

    rows_revenue = []
    try:
        from sponsors_core.adapters import all_adapters as _all_ads
        _src_names = {a.code: getattr(a, "name", a.code) for a in _all_ads()}
    except Exception:
        _src_names = {}
    for src, usd in sorted(rev_by_src.items(), key=lambda kv: -kv[1]):
        rows_revenue.append(_adm_row(
            f"{EMOJI['money']} {_src_names.get(src, src)}",
            f"${usd:,.2f}"))
    if not rows_revenue:
        rows_revenue = [_adm_row("Доход от сервисов", "пока нет")]
    rows_revenue.append(_adm_row(f"{EMOJI['growth']} ИТОГО доход", f"${s['revenue_usd']:,.2f}"))

    rows_earnings = [
        _adm_row(f"{EMOJI['tasks']} Задания", f"${s['task_earned']:,.2f}"),
        _adm_row(f"{EMOJI['group']} Рефералка", f"${s['ref_earned']:,.2f}"),
        _adm_row(f"{EMOJI['piggy']} Копилка", f"${s['piggy_earned']:,.2f}"),
        _adm_row(f"{EMOJI['money']} ИТОГО заработано юзерами", f"${s['users_earned_usd']:,.2f}"),
    ]

    rows_wd = [
        _adm_row(f"{EMOJI['card']} Выплачено (paid)", f"${s['total_withdrawn_usd']:,.2f}"),
        _adm_row(f"{EMOJI['clock']} В заявках (pending)", f"${s['pending_wd_usd']:,.2f} ({s['pending_wd_cnt']})"),
    ]
    for m in ("stars", "gifts", "cryptobot", "xrocket"):
        d = s["wd_by_method"].get(m)
        if not d or not (d["paid_n"] or d["pend_n"]):
            continue
        rows_wd.append(_adm_row(
            f"{EMOJI['money']} {WD_METHOD_NAMES.get(m, m)}",
            f"{d['paid_n']} опл. ${d['paid_usd']:,.2f} | {d['pend_n']} заявок ${d['pend_usd']:,.2f}"))
    other = {m: d for m, d in s["wd_by_method"].items() if m and m not in WD_METHOD_NAMES}
    for m, d in other.items():
        rows_wd.append(_adm_row(
            f"{EMOJI['money']} {m}",
            f"{d['paid_n']} опл. ${d['paid_usd']:,.2f} | {d['pend_n']} заявок ${d['pend_usd']:,.2f}"))

    rows_profit = [
        _adm_row(f"{EMOJI['briefcase']} Доход от сервисов", f"${s['revenue_usd']:,.2f}"),
        _adm_row(f"{EMOJI['card']} Выплачено юзерам", f"-${s['total_withdrawn_usd']:,.2f}"),
        _adm_row(f"{EMOJI['growth']} Прибыль (доход − выплачено)", f"${s['profit_usd']:,.2f} ({s['profit_rub']:,.0f}₽)"),
        _adm_row(f"{EMOJI['clock']} В заявках на вывод", f"${s['pending_wd_usd']:,.2f} ({s['pending_wd_cnt']})"),
    ]

    html = _dash_header(s) + (
        f'{EMOJI["money"]} <b>Откуда деньги (спонсоры)</b>'
        f'<table striped compact>' + "".join(rows_revenue) + '</table><br>'

        f'{EMOJI["wallet"]} <b>Заработок юзеров</b>'
        f'<table striped compact>' + "".join(rows_earnings) + '</table><br>'

        f'{EMOJI["card"]} <b>Выводы юзеров</b>'
        f'<table striped compact>' + "".join(rows_wd) + '</table><br>'

        f'{EMOJI["growth"]} <b>Прибыль владельца</b>'
        f'<table striped compact>' + "".join(rows_profit) + '</table>'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    return html, kb


@dp.message(Command("stats"))
async def cmd_stats(message: Message):
    """Главная админ-панель /stats."""
    if message.from_user.id != ADMIN_ID:
        return
    s, kb = await _admin_dash()
    png = await render_admin_dash_card(s)
    html = _dash_html(s)
    from aiogram.types import InputRichMessageMedia, InputMediaPhoto
    rich = InputRichMessage(
        html=_rh(html),
        media=[InputRichMessageMedia(id="adm", media=InputMediaPhoto(media=BufferedInputFile(png, "adm.jpg")))])
    sent = await bot.send_rich_message(message.chat.id, rich, reply_markup=kb)
    await _set_main(message.from_user.id, sent.message_id)


# Admin callback handlers
@dp.callback_query(F.data == "admin_stats_main")
async def admin_stats_main(callback: CallbackQuery):
    """Refresh main dashboard — редактирует текущее сообщение."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    s, kb = await _admin_dash()
    png = await render_admin_dash_card(s)
    html = _dash_html(s)
    from aiogram.types import InputRichMessageMedia, InputMediaPhoto
    await _rich_edit(
        callback, html, kb,
        media=[InputRichMessageMedia(id="adm", media=InputMediaPhoto(media=BufferedInputFile(png, "adm.jpg")))])
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_finance")
async def admin_finance(callback: CallbackQuery):
    """Раздел Финансы - детальная денежная статистика."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    html, kb = await _admin_finance()
    from aiogram.types import InputRichMessageMedia, InputMediaPhoto
    await _rich_edit(
        callback, html, kb,
        media=[InputRichMessageMedia(id="adm", media=InputMediaPhoto(media=HELP_PHOTO_FID))])
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_ads")
async def admin_ads(callback: CallbackQuery):
    """Раздел Реклама - заглушка."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    html = (
        f'<h1>{EMOJI["megaphone"]} Реклама</h1><br>'
        f'<blockquote>{EMOJI["info"]} <b>В разработке</b></blockquote><br>'
        f'<b>Здесь будет покупка рекламы и размещение объявлений,</b><br>'
        f'<b>в том числе через мини-апп.</b><br><br>'
        f'{EMOJI["clock"]} <i>Ожидайте обновлений...</i>'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_users")
async def admin_users(callback: CallbackQuery):
    """Раздел Пользователи - детальная статистика."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    now = int(time.time())
    day_ago = now - 86400
    week_ago = now - 604800
    month_ago = now - 2592000
    
    async with connect_db() as db:
        cur = await db.execute("SELECT COUNT(*) FROM users")
        total = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE created_at >= ?", (day_ago,))
        new_24h = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE created_at >= ?", (week_ago,))
        new_7d = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE created_at >= ?", (month_ago,))
        new_30d = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE currency IS NULL OR currency = ''")
        bots = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE currency = 'usdt'")
        usdt = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE currency = 'stars'")
        stars = (await cur.fetchone())[0] or 0

        # Активные (сделавшие хотя бы 1 задание)
        cur = await db.execute("SELECT COUNT(DISTINCT user_id) FROM credits WHERE kind='task' AND status != 'clawed'")
        active_total = (await cur.fetchone())[0] or 0

        cur = await db.execute("SELECT COUNT(DISTINCT user_id) FROM credits WHERE kind='task' AND status != 'clawed' AND created_at >= ?", (day_ago,))
        active_24h = (await cur.fetchone())[0] or 0

        cur = await db.execute("SELECT COUNT(DISTINCT user_id) FROM credits WHERE kind='task' AND status != 'clawed' AND created_at >= ?", (week_ago,))
        active_7d = (await cur.fetchone())[0] or 0

        cur = await db.execute("SELECT COUNT(DISTINCT user_id) FROM credits WHERE kind='task' AND status != 'clawed' AND created_at >= ?", (month_ago,))
        active_30d = (await cur.fetchone())[0] or 0

        # Онлайн по last_seen: любая кнопка/команда обновляет метку (middleware)
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE last_seen >= ?", (now - 300,))
        online_5m = (await cur.fetchone())[0] or 0
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE last_seen >= ?", (day_ago,))
        online_24h = (await cur.fetchone())[0] or 0
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE last_seen >= ?", (week_ago,))
        online_7d = (await cur.fetchone())[0] or 0
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE last_seen >= ?", (month_ago,))
        online_30d = (await cur.fetchone())[0] or 0

        # По языкам (если есть колонка)
        lang_stats = []
        try:
            cur = await db.execute("SELECT language, COUNT(*) FROM users WHERE language IS NOT NULL GROUP BY language")
            lang_stats = await cur.fetchall()
        except Exception:
            pass

    rows_main = [
        _adm_row(f"{EMOJI['user']} Всего", f"{total:,}"),
        _adm_row(f"{EMOJI['refresh']} Новые 24ч / 7д / 30д", f"{new_24h:,} / {new_7d:,} / {new_30d:,}"),
        _adm_row(f"{EMOJI['robot']} Боты (нет валюты)", f"{bots:,}"),
        _adm_row(f"{EMOJI['wallet']} Люди USDT", f"{usdt:,}"),
        _adm_row(f"{EMOJI['star']} Люди Stars", f"{stars:,}"),
    ]

    rows_active = [
        _adm_row(f"{EMOJI['check']} Активные (≥1 задание)", f"{active_total:,}"),
        _adm_row(f"{EMOJI['clock']} Активные 24ч / 7д / 30д", f"{active_24h:,} / {active_7d:,} / {active_30d:,}"),
    ]

    rows_online = [
        _adm_row(f"{EMOJI['eyes']} Онлайн 5 мин", f"{online_5m:,}"),
        _adm_row(f"{EMOJI['clock']} Онлайн 24ч / 7д / 30д", f"{online_24h:,} / {online_7d:,} / {online_30d:,}"),
    ]
    
    rows_langs = [_adm_row(lang.upper() if lang else "?", f"{cnt:,}") for lang, cnt in lang_stats] or [_adm_row("Нет данных", "")]
    
    html = (
        f'<h1>{EMOJI["user"]} Пользователи</h1><br>'
        f'<blockquote>{EMOJI["chart"]} <b>Детальная статистика пользователей</b></blockquote><br>'
        
        f'<b>Общее</b>'
        f'<table striped compact>' + "".join(rows_main) + '</table><br>'
        
        f'<b>Активность (задания)</b>'
        f'<table striped compact>' + "".join(rows_active) + '</table><br>'

        f'<b>Онлайн (любое действие)</b>'
        f'<table striped compact>' + "".join(rows_online) + '</table><br>'

        f'<b>Языки</b>'
        f'<table striped compact>' + "".join(rows_langs) + '</table>'
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Обновить", callback_data="admin_users", icon_custom_emoji_id="5348235921433080508")],
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_refs")
async def admin_refs(callback: CallbackQuery):
    """Раздел Рефералка - подробная статистика + мини-топ рефоводов."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    now = int(time.time())
    
    async with connect_db() as db:
        # Общая статистика
        cur = await db.execute("""
            SELECT COUNT(*) FROM users WHERE referrer_id IS NOT NULL
        """)
        total_referred = (await cur.fetchone())[0] or 0
        
        # 1 уровень — приглашённые юзерами без реферера (корни реф-дерева)
        cur = await db.execute("""
            SELECT COUNT(*) FROM users u
            JOIN users r ON u.referrer_id = r.user_id
            WHERE r.referrer_id IS NULL
        """)
        l1_count = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("""
            SELECT COUNT(DISTINCT u2.user_id) FROM users u1
            JOIN users u2 ON u2.referrer_id = u1.user_id
            WHERE u1.referrer_id IS NOT NULL
        """)
        l2_count = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("""
            SELECT COUNT(DISTINCT u3.user_id) FROM users u1
            JOIN users u2 ON u2.referrer_id = u1.user_id
            JOIN users u3 ON u3.referrer_id = u2.user_id
            WHERE u1.referrer_id IS NOT NULL
        """)
        l3_count = (await cur.fetchone())[0] or 0
        
        # Подписки по рефералам
        cur = await db.execute("""
            SELECT COUNT(*) FROM credits WHERE kind='ref' AND status != 'clawed'
        """)
        ref_subs = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("""
            SELECT SUM(amount_usd) FROM credits WHERE kind='ref' AND status != 'clawed'
        """)
        ref_earned = (await cur.fetchone())[0] or 0.0
        
        # Топ-10 рефоводов по заработку
        cur = await db.execute("""
            SELECT referrer_id, COUNT(*) as invited, SUM(amount_usd) as earned
            FROM credits WHERE kind='ref' AND status != 'clawed'
            GROUP BY referrer_id
            ORDER BY earned DESC LIMIT 10
        """)
        top_refs = await cur.fetchall()
        
        # Получаем имена для топ-10
        top_ref_data = []
        if top_refs:
            ids = [r[0] for r in top_refs]
            ph = ",".join("?" * len(ids))
            cur = await db.execute(
                f"SELECT user_id, full_name, username FROM users WHERE user_id IN ({ph})",
                tuple(ids))
            names = {r[0]: (r[1], r[2]) for r in await cur.fetchall()}
            
            for i, (rid, invited, earned) in enumerate(top_refs, 1):
                fn, un = names.get(rid, (None, None))
                name = _clickable_name(rid, fn, un)
                top_ref_data.append(f"{i}. {name} — <b>{invited}</b> приглашено / <b>${earned:.2f}</b>")
    
    rows_main = [
        _adm_row(f"{EMOJI['group']} Всего приглашено", f"{total_referred:,}"),
        _adm_row(f"{EMOJI['trophy']} 1 уровень", f"{l1_count:,}"),
        _adm_row(f"{EMOJI['trophy']} 2 уровень", f"{l2_count:,}"),
        _adm_row(f"{EMOJI['trophy']} 3 уровень", f"{l3_count:,}"),
        _adm_row(f"{EMOJI['tasks']} Подписок по рефералам", f"{ref_subs:,}"),
        _adm_row(f"{EMOJI['money']} Заработок рефов", f"${ref_earned:,.2f}"),
    ]
    
    top_lines = "\n".join(top_ref_data) if top_ref_data else "<b>Пока нет данных</b>"
    
    html = (
        f'<h1>{EMOJI["group"]} Реферальная программа</h1><br>'
        f'<blockquote>{EMOJI["chart"]} <b>Статистика по уровням и заработок</b></blockquote><br>'
        
        f'<b>Общая</b>'
        f'<table striped compact>' + "".join(rows_main) + '</table><br>'
        
        f'<b>🏆 Топ-10 рефоводов (по заработку)</b>'
        f'<blockquote>{top_lines}</blockquote>'
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Обновить", callback_data="admin_refs", icon_custom_emoji_id="5348235921433080508")],
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_sponsors")
async def admin_sponsors(callback: CallbackQuery):
    """Раздел Спонсоры - статистика по каждому сервису (все адаптеры)."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return

    from sponsors_core.adapters import all_adapters
    from sponsors_core.integration import SponsorIntegration
    from sponsors_core.stats import pool_metrics
    from sponsors_core import db as sdb
    adapters = all_adapters()
    integration = sponsor_integration  # global instance — startup() already populated _adapters (proxy + per-bot keys)
    usd_rub = await _get_usd_rub_rate()
    pool = await pool_metrics("tasks")
    by_source = pool["by_source"]
    # Единый источник заработка — тот же, что в дашборде/финансах.
    try:
        from sponsors_core.stats import sponsors_earned as _sponsors_earned
        earned_map = await _sponsors_earned(integration, "tasks")
    except Exception:
        earned_map = {}

    # По ботам — все bot_name из sponsors.db (tasks, miner, hearts, krug, ...)
    bot_rows = []
    try:
        bots: dict[str, dict] = {}
        async with aiosqlite.connect(sdb.DB_PATH) as sdb_conn:
            cur = await sdb_conn.execute(
                """SELECT bot_name, user_id, sponsor_id FROM user_subscriptions
                   WHERE status='subscribed'""")
            for b, u, sid in await cur.fetchall():
                d = bots.setdefault(b or "?", {"subs": 0, "users": set(), "pairs": set()})
                d["subs"] += 1
                d["users"].add(u)
                d["pairs"].add((u, sid))
            cur = await sdb_conn.execute(
                """SELECT bot_name, user_id, sponsor_id FROM subscription_events
                   WHERE action='subscribed'""")
            for b, u, sid in await cur.fetchall():
                d = bots.setdefault(b or "?", {"subs": 0, "users": set(), "pairs": set()})
                d["users"].add(u)
                if sid is not None:
                    d["pairs"].add((u, sid))
        for b, d in sorted(bots.items()):
            bot_rows.append(_adm_row(
                f"{EMOJI['robot']} {b}",
                f"{len(d['pairs']):,} подписок / {len(d['users']):,} юзеров"))
    except Exception as e:
        print(f"admin sponsors bots stats failed: {e}")

    total_subs = 0
    total_revenue_rub = 0.0
    sections = []

    # API-статистику всех адаптеров запрашиваем параллельно
    # piarflow: отдельный endpoint get_piarflow_stats (bot+balance), у адаптера нет get_stats
    pf_stats_raw, *rest = await asyncio.gather(
        integration.get_piarflow_stats(),
        *(integration.get_service_stats(ad.code) for ad in adapters if ad.code != "piarflow"),
        return_exceptions=True)
    stats_by_code = {}
    if isinstance(pf_stats_raw, Exception):
        stats_by_code["piarflow"] = {"ok": False, "error": str(pf_stats_raw)}
    else:
        stats_by_code["piarflow"] = pf_stats_raw
    _others = [ad.code for ad in adapters if ad.code != "piarflow"]
    for code, r in zip(_others, rest):
        stats_by_code[code] = r if not isinstance(r, Exception) else {"ok": False, "error": str(r)}

    for ad in adapters:
        source = ad.code
        name = source.upper()
        slot = by_source.get(source, {})
        pool_subs = slot.get("subscribed", 0)
        pool_users = slot.get("unique_users", 0)
        est_rub = slot.get("earned_est", 0.0)

        stats = stats_by_code.get(source) or {}
        api_ok = bool(stats.get("ok"))
        subs_api = 0
        earned_display = ""
        earned_rub = est_rub
        earned_usd = 0.0
        api_err = ""

        if api_ok:
            try:
                if source == "piarflow":
                    bot_stats = stats.get("bot", {})
                    subs_api = bot_stats.get("subscribers", 0)
                    earned_rub = float(stats.get("totals", {}).get("earned") or earned_rub)
                elif source == "flowly":
                    subs_api = stats.get("total_subs", 0) or stats.get("profile", {}).get("subs", 0)
                    earned_rub = float(stats.get("total_earned_rub", 0) or earned_rub)
                elif source == "flyer":
                    subs_api = stats.get("profile", {}).get("result", {}).get("subs", 0)
                    earned_rub = float(stats.get("profile", {}).get("result", {}).get("earned", 0) or earned_rub)
                elif source == "mgram":
                    earned_rub = float(stats.get("earnings", {}).get("total_earned", 0) or earned_rub)
                elif source in ("tgrass", "trafsly", "botohub"):
                    earned_rub = float(stats.get("total_earned", stats.get("total_earned_rub", 0)) or earned_rub)
                elif source == "traffy":
                    earned_usd = float(stats.get("total_earned_usd", 0) or 0)
                    earned_rub = float(stats.get("total_earned_rub", 0) or 0)
                elif source == "linkni":
                    subs_api = stats.get("total_subs", 0)
                    earned_usd = float(stats.get("total_earned_usd", 0) or 0)
                    earned_rub = float(stats.get("total_earned_rub", 0) or 0)
            except Exception as e:
                api_err = str(e)

        # Для traffy/linkni API возвращает earned_usd и earned_rub уже сконвертированные
        # Для остальных сервисов earned_rub в рублях, переводим в USD для внутреннего учёта
        if source in ("traffy", "linkni"):
            # earned_usd и earned_rub уже правильные из API
            pass
        else:
            # earned_rub в рублях, конвертируем в USD
            earned_usd = earned_rub / usd_rub if usd_rub else 0.0

        if source in ("traffy", "linkni"):
            earned_display = f"${earned_usd:,.2f} / {earned_rub:,.2f}₽"
        else:
            earned_display = f"{earned_rub:,.2f}₽"

        # Заработок — строго из sponsors_earned (как в дашборде), иначе
        # ИТОГО секции не сойдётся с прибылью админа.
        emap = earned_map.get(source)
        if emap:
            earned_rub = emap
            earned_usd = earned_rub / usd_rub if usd_rub else earned_usd
            if source in ("traffy", "linkni"):
                earned_display = f"${earned_usd:,.2f} / {earned_rub:,.2f}₽"
            else:
                earned_display = f"{earned_rub:,.2f}₽"

        subs_show = subs_api or pool_subs
        total_subs += subs_show
        total_revenue_rub += earned_rub

        extra = ""
        if not api_ok:
            extra = f' {EMOJI["mute"]}<i>API: {stats.get("error", "n/a") if stats else "n/a"}</i>'
        elif api_err:
            extra = f' {EMOJI["warn"]}<i>parse: {api_err}</i>'

        sections.append(
            f'<b>{EMOJI["tab_sponsors"]} {name}</b>'
            f'<table striped compact>'
            + _adm_row(f'{EMOJI["tasks"]} Подписок', f'{subs_show:,}')
            + _adm_row(f'{EMOJI["group"]} Уник. юзеров', f'{pool_users:,}')
            + _adm_row(f'{EMOJI["money"]} Заработано', earned_display + extra)
            + f'</table><br>'
        )

    html = (
        f'<h1>{EMOJI["tab_sponsors"]} Спонсоры / Задания</h1><br>'
        f'<blockquote>{EMOJI["chart"]} <b>Все адаптеры: pool-статистика + API где доступно</b></blockquote><br>'

        f'<b>ИТОГО: Подписок {total_subs:,} | Заработано ~{total_revenue_rub:,.2f}₽</b>'
        f'<table striped compact>'
        + _adm_row("Всего подписок (pool)", f'{pool["total"]["subscribed"]:,}')
        + _adm_row("Уник. юзеров (все сервисы)", f'{pool["total"]["unique_users"]:,}')
        + _adm_row("Выдано спонсоров", f'{pool["total"]["issued"]:,}')
        + _adm_row("Отписок / штрафов", f'{pool["total"]["unsubscribed"]:,} / {pool["total"]["active_penalties"]:,}')
        + f'</table><br>'

        + '<b>По ботам (sponsors.db)</b>'
        + '<table striped compact>' + "".join(bot_rows or [_adm_row("Нет данных", "")]) + '</table><br>'

        + "".join(sections)
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Обновить", callback_data="admin_sponsors", icon_custom_emoji_id="5348235921433080508")],
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_tasks")
async def admin_tasks(callback: CallbackQuery):
    """Раздел Задания - заглушка для будущего типа заданий."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    html = (
        f'<h1>{EMOJI["tasks"]} Задания (новая система)</h1><br>'
        f'<blockquote>{EMOJI["info"]} <b>В разработке</b></blockquote><br>'
        f'<b>Здесь будет новый тип заданий с более высокой наградой,</b><br>'
        f'<b>для выполнения которых нужен ряд определённых действий.</b><br><br>'
        f'{EMOJI["clock"]} <i>Ожидайте обновлений...</i>'
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_piggy")
async def admin_piggy(callback: CallbackQuery):
    """Раздел Копилка - билеты, заработок, топ заработчиков."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    now = int(time.time())
    
    async with connect_db() as db:
        cur = await db.execute("SELECT COUNT(*) FROM piggy_events WHERE status='finished'")
        finished = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT COUNT(*) FROM piggy_events WHERE status='active'")
        active = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT SUM(pool_usd) FROM piggy_events WHERE status='finished'")
        total_pool = (await cur.fetchone())[0] or 0.0
        
        cur = await db.execute("SELECT COUNT(DISTINCT user_id) FROM piggy_contrib WHERE clawed=0")
        participants = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT COUNT(*), SUM(amount_usd) FROM piggy_contrib WHERE clawed=0")
        tickets_total, tickets_usd = await cur.fetchone() or (0, 0.0)
        
        # Билеты по типам (kind пишется в piggy_contrib с момента добавления колонки)
        cur = await db.execute("""
            SELECT
                SUM(CASE WHEN kind='task' THEN 1 ELSE 0 END) as task_tickets,
                SUM(CASE WHEN kind='ref' THEN 1 ELSE 0 END) as ref_tickets,
                SUM(CASE WHEN kind NOT IN ('task','ref') OR kind='' OR kind IS NULL THEN 1 ELSE 0 END) as other_tickets,
                SUM(CASE WHEN kind='task' THEN amount_usd ELSE 0 END) as task_usd,
                SUM(CASE WHEN kind='ref' THEN amount_usd ELSE 0 END) as ref_usd
            FROM piggy_contrib
            WHERE clawed=0
        """)
        ticket_types = await cur.fetchone()
        
        # Топ заработчиков копилки
        cur = await db.execute("""
            SELECT user_id, SUM(amount_usd) as earned
            FROM piggy_winners
            GROUP BY user_id
            ORDER BY earned DESC LIMIT 10
        """)
        top_piggy = await cur.fetchall()
        
        top_data = []
        if top_piggy:
            ids = [r[0] for r in top_piggy]
            ph = ",".join("?" * len(ids))
            cur = await db.execute(
                f"SELECT user_id, full_name, username FROM users WHERE user_id IN ({ph})",
                tuple(ids))
            names = {r[0]: (r[1], r[2]) for r in await cur.fetchall()}
            
            for i, (uid, earned) in enumerate(top_piggy, 1):
                fn, un = names.get(uid, (None, None))
                name = _clickable_name(uid, fn, un)
                top_data.append(f"{i}. {name} — <b>${earned:.2f}</b>")
    
    rows_main = [
        _adm_row(f"{EMOJI['note']} Завершено", f"{finished}"),
        _adm_row(f"{EMOJI['refresh']} Активно", f"{active}"),
        _adm_row(f"{EMOJI['gift']} Призовой фонд", f"${total_pool:.2f}"),
        _adm_row(f"{EMOJI['group']} Участников", f"{participants:,}"),
        _adm_row(f"{EMOJI['sparkles']} Всего билетов", f"{tickets_total:,}"),
    ]
    
    ticket_rows = []
    if ticket_types:
        task_t, ref_t, other_t, task_u, ref_u = ticket_types
        ticket_rows = [
            _adm_row(f"{EMOJI['tasks']} За задания", f"{task_t or 0:,} (${task_u or 0:.2f})"),
            _adm_row(f"{EMOJI['group']} За рефералы", f"{ref_t or 0:,} (${ref_u or 0:.2f})"),
        ]
        if other_t:
            ticket_rows.append(_adm_row("Прочие (до миграции)", f"{other_t:,}"))
    else:
        ticket_rows = [_adm_row("По типам", "нет данных")]
    
    top_lines = "\n".join(top_data) if top_data else "<b>Пока нет победителей</b>"
    
    html = (
        f'<h1>{EMOJI["piggy"]} Копилка</h1><br>'
        f'<blockquote>{EMOJI["chart"]} <b>Статистика Новогодней/Сезонной копилки</b></blockquote><br>'
        
        f'<b>Общая</b>'
        f'<table striped compact>' + "".join(rows_main) + '</table><br>'
        
        f'<b>Билеты по источникам</b>'
        f'<table striped compact>' + "".join(ticket_rows) + '</table><br>'
        
        f'<b>🏆 Топ-10 заработчиков копилки</b>'
        f'<blockquote>{top_lines}</blockquote>'
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Обновить", callback_data="admin_piggy", icon_custom_emoji_id="5348235921433080508")],
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_tops")
async def admin_tops(callback: CallbackQuery):
    """Раздел Топы - несколько метрик."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    now = int(time.time())
    day_ago = now - 86400
    
    async with connect_db() as db:
        # Топ по подпискам (24ч)
        cur = await db.execute("""
            SELECT user_id, COUNT(*) as cnt
            FROM credits WHERE kind='task' AND status != 'clawed' AND created_at >= ?
            GROUP BY user_id ORDER BY cnt DESC LIMIT 10
        """, (day_ago,))
        top_subs_24h = await cur.fetchall()
        
        # Топ по подпискам (все время)
        cur = await db.execute("""
            SELECT user_id, COUNT(*) as cnt
            FROM credits WHERE kind='task' AND status != 'clawed'
            GROUP BY user_id ORDER BY cnt DESC LIMIT 10
        """)
        top_subs_all = await cur.fetchall()
        
        # Топ по рефералам (заработок)
        cur = await db.execute("""
            SELECT referrer_id, SUM(amount_usd) as earned
            FROM credits WHERE kind='ref' AND status != 'clawed'
            GROUP BY referrer_id ORDER BY earned DESC LIMIT 10
        """)
        top_refs_earn = await cur.fetchall()
        
        # Топ по выводам
        cur = await db.execute("""
            SELECT user_id, SUM(amount_usd) as withdrawn
            FROM withdrawals WHERE status='paid'
            GROUP BY user_id ORDER BY withdrawn DESC LIMIT 10
        """)
        top_withdrawn = await cur.fetchall()
        
        # Топ по балансу
        cur = await db.execute("""
            SELECT user_id, balance FROM users WHERE balance > 0 ORDER BY balance DESC LIMIT 10
        """)
        top_balance = await cur.fetchall()
    
    async def format_top(title: str, data: list, value_label: str) -> str:
        if not data:
            return f'<b>{title}</b><br><blockquote><b>Нет данных</b></blockquote><br>'
        
        ids = [r[0] for r in data]
        ph = ",".join("?" * len(ids))
        async with connect_db() as db:
            cur = await db.execute(
                f"SELECT user_id, full_name, username FROM users WHERE user_id IN ({ph})",
                tuple(ids))
            names = {r[0]: (r[1], r[2]) for r in await cur.fetchall()}
        
        lines = []
        for i, (uid, val) in enumerate(data, 1):
            fn, un = names.get(uid, (None, None))
            name = _clickable_name(uid, fn, un)
            lines.append(f"{i}. {name} — <b>{val:,}</b>" if isinstance(val, int) else f"{i}. {name} — <b>${val:.2f}</b>")
        
        return f'<b>{title}</b><br><blockquote>{"<br>".join(lines)}</blockquote><br>'
    
    html = (
        f'<h1>{EMOJI["trophy"]} Топы</h1><br>'
        f'<blockquote>{EMOJI["chart"]} <b>Различные рейтинги игроков</b></blockquote><br>'
        
        + await format_top(f"{EMOJI['tasks']} Топ подписок (24ч)", top_subs_24h, "подписок")
        + await format_top(f"{EMOJI['tasks']} Топ подписок (все время)", top_subs_all, "подписок")
        + await format_top(f"{EMOJI['group']} Топ рефоводов (заработок)", top_refs_earn, "$")
        + await format_top(f"{EMOJI['money']} Топ выводов", top_withdrawn, "$")
        + await format_top(f"{EMOJI['wallet']} Топ балансов", top_balance, "$")
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Обновить", callback_data="admin_tops", icon_custom_emoji_id="5348235921433080508")],
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data.startswith("admin_audit_"))
async def admin_audit(callback: CallbackQuery):
    """Аудит действий - последние 500 действий, по 50 на страницу."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    if callback.data == "admin_audit_info":
        await callback.answer("500 последних действий, по 50 на страницу")
        return
    try:
        page = int(callback.data.rsplit("_", 1)[1])
    except (ValueError, IndexError):
        page = 0
    page = max(0, min(page, 9))
    per_page = 50
    offset = page * per_page
    
    async with connect_db() as db:
        # Собираем действия из разных таблиц
        actions = []
        
        # Подписки
        cur = await db.execute("""
            SELECT user_id, 'sub' as type, source, url, amount_usd, created_at
            FROM credits WHERE kind='task' AND status != 'clawed'
            ORDER BY created_at DESC LIMIT ?
        """, (per_page + offset,))
        subs = await cur.fetchall()
        
        # Реф-бонусы
        cur = await db.execute("""
            SELECT user_id, 'ref' as type, source, url, amount_usd, created_at
            FROM credits WHERE kind='ref' AND status != 'clawed'
            ORDER BY created_at DESC LIMIT ?
        """, (per_page + offset,))
        refs = await cur.fetchall()
        
        # Регистрации (выбор валюты)
        cur = await db.execute("""
            SELECT user_id, 'reg' as type, currency as source, '' as url, 0 as amount, created_at
            FROM users WHERE currency IS NOT NULL AND currency != ''
            ORDER BY created_at DESC LIMIT ?
        """, (per_page + offset,))
        regs = await cur.fetchall()
        
        # Выводы
        cur = await db.execute("""
            SELECT user_id, 'wd' as type, method as source, '' as url, amount_usd, created_at
            FROM withdrawals WHERE status='paid'
            ORDER BY created_at DESC LIMIT ?
        """, (per_page + offset,))
        wds = await cur.fetchall()
        
        # Пигги вклады
        cur = await db.execute("""
            SELECT user_id, 'piggy' as type, 'contrib' as source, url, amount_usd, created_at
            FROM piggy_contrib WHERE clawed=0
            ORDER BY created_at DESC LIMIT ?
        """, (per_page + offset,))
        piggy = await cur.fetchall()
        
        all_actions = subs + refs + regs + wds + piggy
        all_actions.sort(key=lambda x: x[5], reverse=True)  # sort by created_at
        all_actions = all_actions[:per_page]
        
        # Get names for all unique user_ids
        ids = list(set(a[0] for a in all_actions))
        names = {}
        if ids:
            ph = ",".join("?" * len(ids))
            cur = await db.execute(
                f"SELECT user_id, full_name, username FROM users WHERE user_id IN ({ph})",
                tuple(ids))
            names = {r[0]: (r[1], r[2]) for r in await cur.fetchall()}
        
        lines = []
        type_emoji = {
            'sub': f"{EMOJI['tasks']}",
            'ref': f"{EMOJI['group']}",
            'reg': f"{EMOJI['user']}",
            'wd': f"{EMOJI['money']}",
            'piggy': f"{EMOJI['piggy']}",
        }
        
        for uid, atype, source, url, amount, ts in all_actions:
            fn, un = names.get(uid, (None, None))
            name = _clickable_name(uid, fn, un)
            time_str = time.strftime("%d.%m %H:%M", time.localtime(ts))
            
            if atype == 'sub':
                lines.append(f"{time_str} {type_emoji[atype]} {name} — подписка: <code>{source}</code> +${amount:.4f}")
            elif atype == 'ref':
                lines.append(f"{time_str} {type_emoji[atype]} {name} — реф. бонус {source} +${amount:.4f}")
            elif atype == 'reg':
                lines.append(f"{time_str} {type_emoji[atype]} {name} — регистрация (валюта: {source})")
            elif atype == 'wd':
                lines.append(f"{time_str} {type_emoji[atype]} {name} — вывод {source} ${amount:.4f}")
            elif atype == 'piggy':
                lines.append(f"{time_str} {type_emoji[atype]} {name} — билет в копилку ${amount:.4f}")
    
    total_pages = 10  # 500/50
    lines = lines[:per_page]
    
    html = (
        f'<h1>{EMOJI["clipboard"]} Аудит действий</h1><br>'
        f'<blockquote>{EMOJI["chart"]} <b>Последние 500 действий (стр. {page+1}/{total_pages})</b></blockquote><br>'
        f'<blockquote>{"<br>".join(lines) if lines else "<b>Нет действий</b>"}</blockquote>'
    )
    
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="Назад", callback_data=f"admin_audit_{page-1}", icon_custom_emoji_id="5346005218498749366"))
    nav_row.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="admin_audit_info"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton(text="Вперёд", callback_data=f"admin_audit_{page+1}", icon_custom_emoji_id="5346231249742639365"))
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        nav_row,
        [InlineKeyboardButton(text="Обновить", callback_data=f"admin_audit_{page}", icon_custom_emoji_id="5348235921433080508")],
        [InlineKeyboardButton(text="Назад в меню", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_moderation")
async def admin_moderation(callback: CallbackQuery):
    """Раздел Модерация - проверить юзера, чеки, бан/разбан."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    html = (
        f'<h1>{EMOJI["shield"]} Модерация</h1><br>'
        f'<blockquote>{EMOJI["info"]} <b>Инструменты модерации</b></blockquote><br>'
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Проверить юзера", callback_data="admin_check_user", icon_custom_emoji_id="5348055635885861226"),
            InlineKeyboardButton(text="Чеки", callback_data="admin_checks", icon_custom_emoji_id="5348533712990547627"),
        ],
        [
            InlineKeyboardButton(text="Бан / Разбан", callback_data="admin_ban", icon_custom_emoji_id="5348568648254529148"),
        ],
        [InlineKeyboardButton(text="Назад", callback_data="admin_stats_main", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_check_user")
async def admin_check_user(callback: CallbackQuery, state: FSMContext):
    """Проверить юзера - запрос ID."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    await state.set_state("admin_check_user_id")
    await state.update_data(ac=callback.message.chat.id, am=callback.message.message_id)
    html = (
        f'<h1>Проверить юзера</h1><br>'
        f'<blockquote><b>Пришлите user_id пользователя для проверки.</b></blockquote>'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отмена", callback_data="admin_moderation", icon_custom_emoji_id="5346162259682960806")],
    ])
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.message(StateFilter("admin_check_user_id"))
async def admin_check_user_process(message: Message, state: FSMContext):
    """Обработка ID для проверки юзера."""
    if message.from_user.id != ADMIN_ID:
        return
    
    try:
        target_id = int(message.text.strip())
    except ValueError:
        await message.answer("<b>Неверный ID. Пришлите число.</b>", parse_mode="HTML")
        return

    data = await state.get_data()
    await state.clear()
    ac, am = data.get("ac"), data.get("am")

    async with connect_db() as db:
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (target_id,))
        user = await cur.fetchone()

        if not user:
            await message.answer(f"<b>Пользователь {target_id} не найден</b>", parse_mode="HTML")
            return
        
        cols = [d[0] for d in cur.description]
        u = dict(zip(cols, user))
        last_seen = u.get("last_seen") or 0
        is_banned = bool(u.get("is_banned"))
        last_seen_str = time.strftime("%d.%m.%Y %H:%M", time.localtime(last_seen)) if last_seen else "—"

        # Статистика
        cur = await db.execute("SELECT COUNT(*) FROM credits WHERE user_id=? AND kind='task' AND status != 'clawed'", (target_id,))
        subs = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT SUM(amount_usd) FROM credits WHERE user_id=? AND kind='ref' AND status != 'clawed'", (target_id,))
        ref_earned = (await cur.fetchone())[0] or 0.0
        
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE referrer_id=?", (target_id,))
        invited = (await cur.fetchone())[0] or 0
        
        cur = await db.execute("SELECT SUM(amount_usd) FROM withdrawals WHERE user_id=? AND status='paid'", (target_id,))
        withdrawn = (await cur.fetchone())[0] or 0.0
        
        cur = await db.execute("SELECT COUNT(*) FROM piggy_winners WHERE user_id=?", (target_id,))
        piggy_wins = (await cur.fetchone())[0] or 0
        
        # Реф-цепочка
        chain = []
        cur_uid = u.get('referrer_id')
        for lvl in (1, 2, 3):
            if not cur_uid:
                break
            cur = await db.execute("SELECT user_id, full_name, username, referrer_id FROM users WHERE user_id=?", (cur_uid,))
            row = await cur.fetchone()
            if not row:
                break
            chain.append((lvl, row[0], row[1] or row[2] or str(row[0])))
            cur_uid = row[3]
    
    chain_text = " → ".join([f"L{l}: <a href='tg://user?id={uid}'><b>{escape(name)}</b></a>" for l, uid, name in chain]) or "нет"
    
    html = (
        f'<h1>{EMOJI["search"]} Профиль: {_clickable_name(target_id, u.get("full_name"), u.get("username"))}</h1><br>'
        f'<table striped compact>'
        + _adm_row("ID", f'<code>{target_id}</code>')
        + _adm_row("Username", f'@{u.get("username") or "—"}')
        + _adm_row("Валюта", u.get("currency") or "не выбрана")
        + _adm_row(f'{EMOJI["wallet"]} Баланс', f'${u.get("balance", 0):.4f}')
        + _adm_row(f'{EMOJI["clock"]} Холд', f'${u.get("held_balance", 0):.4f}')
        + _adm_row(f'{EMOJI["tasks"]} Подписок', f'{subs}')
        + _adm_row(f'{EMOJI["group"]} Реф. заработок', f'${ref_earned:.2f}')
        + _adm_row(f'{EMOJI["group"]} Приглашено', f'{invited}')
        + _adm_row(f'{EMOJI["money"]} Выведено', f'${withdrawn:.2f}')
        + _adm_row(f'{EMOJI["piggy"]} Побед в копилке', f'{piggy_wins}')
        + _adm_row("Реф. цепочка", chain_text)
        + _adm_row(f'{EMOJI["eyes"]} Последняя активность', last_seen_str)
        + _adm_row(f'{EMOJI["ban"]} Статус', "🚫 Забанен" if is_banned else "✅ Активен")
        + f'</table>'
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366")],
    ])

    if ac and am:
        try:
            await bot.edit_message_text(
                None, chat_id=ac, message_id=am,
                rich_message=InputRichMessage(html=_rh(html)), reply_markup=kb)
            return
        except Exception:
            pass
    await message.answer(_plain(html), reply_markup=kb)


@dp.callback_query(F.data == "admin_checks")
async def admin_checks(callback: CallbackQuery):
    """Чеки - заглушка (нет чеков в tasks)."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    html = (
        f'<h1>Чеки</h1><br>'
        f'<blockquote><b>В tasks боте система чеков не используется.</b></blockquote><br>'
        f'Выводы обрабатываются через админку (wd_ok_/wd_no_).'
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366")],
    ])
    
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.callback_query(F.data == "admin_ban")
async def admin_ban(callback: CallbackQuery, state: FSMContext):
    """Бан/разбан - запрос ID."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    
    await state.set_state("admin_ban_id")
    html = (
        f'<h1>Бан / Разбан</h1><br>'
        f'<blockquote><b>Пришлите user_id для бана или "user_id unban" для разбана.</b></blockquote>'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отмена", callback_data="admin_moderation", icon_custom_emoji_id="5346162259682960806")],
    ])
    await _rich_edit(callback, html, kb)
    _answer_soon(callback)


@dp.message(StateFilter("admin_ban_id"))
async def admin_ban_process(message: Message, state: FSMContext):
    """Обработка бана/разбана."""
    if message.from_user.id != ADMIN_ID:
        return
    
    await state.clear()
    parts = message.text.strip().split()

    if not parts:
        await message.answer("<b>Пустой ввод</b>", parse_mode="HTML")
        return

    try:
        target_id = int(parts[0])
    except ValueError:
        await message.answer("<b>Неверный ID</b>", parse_mode="HTML")
        return

    is_unban = len(parts) > 1 and parts[1].lower() == "unban"

    async with connect_db() as db:
        cur = await db.execute("SELECT user_id FROM users WHERE user_id=?", (target_id,))
        if not await cur.fetchone():
            await message.answer(f"<b>Пользователь {target_id} не найден</b>", parse_mode="HTML")
            return
        await db.execute("UPDATE users SET is_banned=? WHERE user_id=?",
                         (0 if is_unban else 1, target_id))
        await db.commit()
    _ban_cache.pop(target_id, None)

    action = "разбанен" if is_unban else "забанен"
    await message.answer(
        f"<b>Пользователь <code>{target_id}</code> {action}</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Назад", callback_data="admin_moderation", icon_custom_emoji_id="5346005218498749366")
        ]])
    )



if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
    except Exception:
        traceback.print_exc()
