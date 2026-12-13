from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.inputs import Name


class Contact(BaseModel):
    name: Name
    mobile: str = Field("", max_length=40)
    picture: str = Field("", max_length=360000)


class User(Contact):
    email: EmailStr | None = None
    password: str = ""
    temporary: bool = False
    employee_id: str = Field("", max_length=70)
    department: str = Field("", max_length=120)
    designation: str = Field("", max_length=120)
    role: Name = "viewer"
    site_ids: list[str] = []
    customer_id: str | None = None
    all_sites: bool = False
    can_ack: bool = True
    overrides: dict[str, bool] = {}
    screen_ids: list[str] | None = None
    status: Literal["active", "inactive", "suspended", "archived"] = "active"
    suspended_until: datetime | None = None


class Overview(BaseModel):
    layout: Literal["Process", "Cards", "Table"] | None = None
    screen: str | None = None
    pins: list[str] | None = Field(None, max_length=5)


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dashboards: dict[str, Overview] = Field(default_factory=dict, max_length=500)
    theme: Literal["dark", "light", "system"] = "dark"
    factory: str = ""
    landing: Literal[
        "dashboard",
        "mimics",
        "designer",
        "alarms",
        "trends",
        "reports",
        "devices",
        "tags",
        "ingestion",
        "sites",
        "users",
        "roles",
        "settings",
        "audit",
    ] = "dashboard"
    mimic: str = ""
    timezone: str = ""
    date: Literal["dd MMM yyyy", "dd/MM/yyyy", "MM/dd/yyyy", "yyyy-MM-dd"] = (
        "dd MMM yyyy"
    )
    clock: Literal["12", "24"] = "24"
    precision: int | None = Field(None, ge=0, le=6)
    sidebar: Literal["auto", "expanded", "collapsed"] = "auto"
    layout: Literal["process", "cards", "table"] = "process"
    trend: int = Field(15, ge=1, le=525600)
    density: Literal["comfortable", "compact"] = "comfortable"
    notifications: bool = True

    @field_validator("timezone")
    @classmethod
    def zone(cls, v):
        if v:
            try:
                ZoneInfo(v)
            except (ValueError, ZoneInfoNotFoundError):
                raise ValueError("Invalid timezone")
        return v


class Role(BaseModel):
    label: Name
    permissions: set[str]


class Password(BaseModel):
    current: str = ""
    password: str


class Organization(BaseModel):
    name: Name
    code: str = Field("", max_length=60)
    active: bool = True
    logo: str = Field("", max_length=360000)
    address: str = Field("", max_length=600)
    contact: str = Field("", max_length=300)
    dashboard_title: str = Field("", max_length=100)
    accent: str = Field("", pattern="^(#[a-fA-F0-9]{6})?$")
    report_header: str = Field("", max_length=120)
    report_footer: str = Field("", max_length=120)
