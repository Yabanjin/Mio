"""Shared local daily boundary for the greeting and temporary chat pictures."""
from datetime import datetime, timedelta

RESET_HOUR = 6


def start(now=None):
    now = now or datetime.now()
    boundary = now.replace(hour=RESET_HOUR, minute=0, second=0, microsecond=0)
    return boundary if now >= boundary else boundary - timedelta(days=1)


def day_key():
    return start().date().isoformat()


def next_delay_ms():
    now = datetime.now()
    return max(1, int(((start(now) + timedelta(days=1)).timestamp() - now.timestamp()) * 1000) + 50)
