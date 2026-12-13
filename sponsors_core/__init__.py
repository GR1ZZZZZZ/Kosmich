"""Root-level sponsors_core package re-exporting from bots.sponsors_core."""
from bots.sponsors_core import *  # noqa: F403,F401
from bots.sponsors_core import (
    SponsorIntegration,
    pricing,
    db,
    config,
    integration,
    penalty,
    own,
    models,
    base,
    adapters,
    gate,
    detect,
    stats,
    webhooks,
)
from bots.sponsors_core.models import Sponsor, SubscriptionEvent
from bots.sponsors_core.base import BaseAdapter
from bots.sponsors_core.adapters import get_adapter, all_adapters, register
from bots.sponsors_core.integration import SponsorIntegration as SI