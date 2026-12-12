"""Конфигурация источников и вебхук-сервера. Ключи API — через env/.env."""
import os
from pathlib import Path

# Load .env from project root (supports both python-dotenv and fallback parser)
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

_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
try:
    from dotenv import load_dotenv
    load_dotenv(_ENV_PATH)
except ImportError:
    _load_env_fallback(_ENV_PATH)

WEBHOOK_PORT = int(os.getenv("WEBHOOK_PORT", "8080"))
WEBHOOK_BASE_URL = os.getenv("WEBHOOK_BASE_URL", "")  # напр. https://xxx.ngrok-free.dev

# has_webhooks: True/False/None (не проверено, определяем в Ф1 по докам)
SERVICES = {
    "flyer":    {"name": "Flyer",    "has_webhooks": None, "api_key_env": "FLYER_API_KEY"},
    "subgram":  {"name": "SubGram",  "has_webhooks": None, "api_key_env": "SUBGRAM_API_KEY"},
    "linkni":   {"name": "Linkni",   "has_webhooks": None, "api_key_env": "LINKNI_API_KEY"},
    "traffy":   {"name": "Traffy",   "has_webhooks": None, "api_key_env": "TRAFFY_API_KEY"},
    "tgrass":   {"name": "TGrass",   "has_webhooks": None, "api_key_env": "TGRASS_API_KEY"},
    "botohub":  {"name": "BotoHub",  "has_webhooks": None, "api_key_env": "BOTOHUB_API_KEY"},
    "trafsly":  {"name": "TrafSly",  "has_webhooks": None, "api_key_env": "TRAFSLY_API_KEY", "api_token_env": "TRAFSLY_API_TOKEN"},
    "mgram":    {"name": "MGram",    "has_webhooks": None, "api_key_env": "MGRAM_API_KEY"},
    "piarflow": {"name": "PiarFlow", "has_webhooks": True, "api_key_env": "PIARFLOW_API_KEY", "api_token_env": "PIARFLOW_API_TOKEN"},
    "flowly":   {"name": "Flowly",   "has_webhooks": True, "api_key_env": "FLOWLY_API_KEY"},
}

# Default API keys (fallback if env not set) — для разработки
DEFAULT_API_KEYS = {
    "piarflow": "6R8mADmx5j2EeGGwFveEyrjSgtdYBnw4",
}


def api_key(code: str) -> str:
    cfg = SERVICES.get(code)
    env_key = os.getenv(cfg["api_key_env"], "") if cfg else ""
    if env_key:
        return env_key
    # Fallback to default for development
    return DEFAULT_API_KEYS.get(code, "")


def api_token(code: str) -> str:
    cfg = SERVICES.get(code)
    return os.getenv(cfg.get("api_token_env", ""), "") if cfg else ""
