"""Цены заданий и доля юзера от заработка сервиса.

Модель: каждый спонсор имеет цену (reward) в native-валюте сервиса
(SOURCE_CCY). Всё нормализуется в USD через курс ЦБ (traffy._usd_rub_rate).
Доля юзера = SPONSOR_USER_SHARE (default 25%), остальное — владельцу бота.

Сервисы без цены в API имеют фиксированную оценку (_fixed_reward:
botohub 0.8₽/$, linkni $0.006, traffy $0.01, trafsly 2₽ — переопределяются
env FIXED_REWARD_<SOURCE> или спец-ключами BOTOHUB_*/LINKNI_*/TRAFFY_*/TRAFSLY_*).
traffy $0.0117/$0.0076 по типу, trafsly 0.8₽ — как botohub 0.8₽).
"""
import os
import time

from .models import Sponsor

USER_SHARE = float(os.getenv("SPONSOR_USER_SHARE", "0.25") or 0.25)

# Global USD/RUB cache: (timestamp, rate)
_USD_RUB_CACHE: tuple[float, float] | None = None
_USD_RUB_TTL = 300.0  # 5 minutes

SOURCE_CCY = {
    "piarflow": "RUB",
    "flyer": "RUB",
    "tgrass": "RUB",
    "mgram": "RUB",
    "trafsly": "RUB",
    "botohub": "RUB",
    "traffy": "USD",
    "linkni": "USD",
}

# Фиксированные цены для сервисов без прайса в API (в SOURCE_CCY).
def _fixed_reward(source: str, kind: str = "") -> float:
    env_val = os.getenv(f"FIXED_REWARD_{source.upper()}")
    if env_val:
        try:
            v = float(env_val)
            if v > 0:
                return v
        except ValueError:
            pass
    if source == "botohub":
        usd = float(os.getenv("BOTOHUB_PAY_PER_SUB_USD", "0") or 0)
        if usd > 0:
            return usd  # USD-режим
        return float(os.getenv("BOTOHUB_PAY_PER_SUB_RUB", "0.8") or 0.8)
    if source == "linkni":
        return float(os.getenv("LINKNI_PAY_PER_SUB_USD", "0.006") or 0.006)
    if source == "traffy":
        if kind in ("bot", "link"):
            return float(os.getenv("TRAFFY_PAY_PER_SUB_BOT_USD", "0.0076") or 0.0076)
        return float(os.getenv("TRAFFY_PAY_PER_SUB_USD", "0.0117") or 0.0117)
    if source == "trafsly":
        return float(os.getenv("TRAFSLY_PAY_PER_SUB_RUB", "0.8") or 0.8)
    if source == "flyer":
        return float(os.getenv("FLYER_PAY_PER_SUB_RUB", "0.8") or 0.8)
    if source == "piarflow":
        return float(os.getenv("PIARFLOW_PAY_PER_SUB_RUB", "0.8") or 0.8)
    if source == "tgrass":
        return float(os.getenv("TGRASS_PAY_PER_SUB_RUB", "0.8") or 0.8)
    if source == "mgram":
        return float(os.getenv("MGRAM_PAY_PER_SUB_RUB", "0.8") or 0.8)
    return 0.0


async def _usd_rub() -> float:
    import aiohttp
    global _USD_RUB_CACHE
    now = time.time()
    if _USD_RUB_CACHE and (now - _USD_RUB_CACHE[0]) < _USD_RUB_TTL:
        return _USD_RUB_CACHE[1]
    from .adapters.traffy import _usd_rub_rate
    async with aiohttp.ClientSession() as s:
        rate = await _usd_rub_rate(s)
    if rate:
        _USD_RUB_CACHE = (now, rate)
    return rate


def source_ccy(source: str) -> str:
    if source == "botohub" and float(os.getenv("BOTOHUB_PAY_PER_SUB_USD", "0") or 0) > 0:
        return "USD"
    return SOURCE_CCY.get(source, "RUB")


def native_price(source: str, reward: float, kind: str = "") -> float:
    """Цена задания в native-валюте: reward, либо фикс для сервисов без прайса."""
    r = float(reward or 0)
    if r <= 0:
        r = _fixed_reward(source, kind)
    return r


async def to_usd(source: str, amount: float) -> float:
    """Сумма в native-валюте сервиса -> USD."""
    amount = float(amount or 0)
    if amount <= 0:
        return 0.0
    if source_ccy(source) == "USD":
        return amount
    rate = await _usd_rub()
    return amount / rate if rate else 0.0


async def price_usd(source: str, reward: float, kind: str = "") -> float:
    """Полная цена задания в USD (оценка заработка сервиса)."""
    return await to_usd(source, native_price(source, reward, kind))


async def user_share_usd(source: str, reward: float, kind: str = "") -> float:
    """Доля юзера (SPONSOR_USER_SHARE) от цены задания, в USD."""
    return (await price_usd(source, reward, kind)) * USER_SHARE


async def sponsor_share_usd(sp: Sponsor) -> float:
    """Доля юзера от Sponsor (sp.source + sp.reward)."""
    return await user_share_usd(sp.source, sp.reward)
