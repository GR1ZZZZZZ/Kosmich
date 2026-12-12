"""Спонсорское ядро MilkGram: единый пул из 9 сервисов, вебхуки, общая БД.

См. PROJECTS/milkflow/ARCHITECTURE.md.
"""
from . import db, config, integration, penalty, own
from .models import Sponsor, SubscriptionEvent
from .base import BaseAdapter
from .adapters import get_adapter, all_adapters, register
from .integration import SponsorIntegration
