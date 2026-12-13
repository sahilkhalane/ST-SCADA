"""Validated platform defaults. Secrets are supplied separately by the deployment."""

import os
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database.db import one


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    application: str = Field("ST-SCADA", min_length=1, max_length=60, pattern=r"\S")
    timezone: str = "Asia/Kolkata"
    default_role: Literal["viewer", "operator", "engineer"] = "viewer"
    session_hours: int = Field(12, ge=1, le=24)
    password_length: int = Field(12, ge=10, le=64)
    mixed_case: bool = False
    attempts: int = Field(8, ge=3, le=50)
    lock_minutes: int = Field(15, ge=1, le=1440)
    temporary_hours: int = Field(24, ge=1, le=72)
    history_days: int = Field(0, ge=0, le=36500)
    alarm_days: int = Field(0, ge=0, le=36500)
    ingestion_days: int = Field(0, ge=0, le=36500)
    communication_seconds: int = Field(60, ge=1, le=86400)
    freshness_seconds: int = Field(6, ge=1, le=86400)
    backup_hours: int = Field(0, ge=0, le=720)
    backup_copies: int = Field(7, ge=1, le=365)

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, v):
        try:
            ZoneInfo(v)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Unknown IANA timezone")
        return v


async def policy(c):
    r = await one(c, "select session_hours,policy from system_settings where id=1")
    return Policy(**{**r["policy"], "session_hours": r["session_hours"]})


def production():
    return os.getenv("APP_ENV", "development") == "production"


def demo():
    return not production() and os.getenv("DEMO") == "true"


def validate_environment():
    if os.getenv("APP_ENV", "development") not in (
        "testing",
        "development",
        "production",
    ):
        raise RuntimeError("Unknown application profile")
    if production():
        from urllib.parse import urlsplit

        origins = os.getenv("ALLOWED_ORIGINS", "").split(",")
        if (
            os.getenv("DEMO", "false") != "false"
            or os.getenv("COOKIE_SECURE", "true") != "true"
        ):
            raise RuntimeError(
                "Production requires secure cookies and simulation disabled"
            )
        for value in origins:
            url = urlsplit(value)
            if (
                url.scheme != "https"
                or not url.hostname
                or "*" in value
                or url.username
                or url.path
                or url.query
                or url.fragment
            ):
                raise RuntimeError("Explicit HTTPS origins required in production")
