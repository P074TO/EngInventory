"""Time zone used for EngInventory's calendar dates."""

from datetime import timedelta, timezone

PHILIPPINE_TIME = timezone(timedelta(hours=8), "PHT")
