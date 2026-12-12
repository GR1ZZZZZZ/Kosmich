"""Реестр адаптеров. Ф1: по одному файлу на сервис, регистрация здесь."""
from ..base import BaseAdapter
from ..config import SERVICES, api_key

_REGISTRY: dict[str, type[BaseAdapter]] = {}


def register(cls: type[BaseAdapter]):
    _REGISTRY[cls.code] = cls


def get_adapter(code: str, cfg: dict | None = None) -> BaseAdapter | None:
    cls = _REGISTRY.get(code)
    if not cls:
        return None
    # Merge service config (api_key) with passed cfg
    service_cfg = SERVICES.get(code, {})
    merged_cfg = {"api_key": api_key(code)}
    if cfg:
        merged_cfg.update(cfg)
    return cls(merged_cfg)


def all_adapters(cfg: dict | None = None) -> list[BaseAdapter]:
    """Create all adapters with optional global config (e.g., proxy)."""
    adapters = []
    for code, cls in _REGISTRY.items():
        service_cfg = SERVICES.get(code, {})
        merged_cfg = {"api_key": api_key(code)}
        if cfg:
            merged_cfg.update(cfg)
        adapters.append(cls(merged_cfg))
    return adapters


# Ф1: по одному файлу на сервис, регистрация ниже
from . import piarflow  # noqa: F401  (эталон)
from . import flyer  # noqa: F401
from . import mgram  # noqa: F401
from . import tgrass  # noqa: F401
from . import botohub  # noqa: F401
from . import trafsly  # noqa: F401
from . import traffy  # noqa: F401
from . import linkni  # noqa: F401
from . import flowly  # noqa: F401

# subgram — по мере проверки доков
