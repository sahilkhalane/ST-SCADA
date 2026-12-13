"""Canonical states shared by historical and live quality calculations."""

from enum import StrEnum


class Quality(StrEnum):
    GOOD = "good"
    BAD = "bad"
    LOST = "lost"
    STALE = "stale"
    OFFLINE = "offline"
    BLOCKED = "blocked"
