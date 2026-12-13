from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

Name = Annotated[str, Field(min_length=1, max_length=180, pattern=r"\S")]


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)
    code: str = Field("", max_length=6)
    replacement: str = Field("", max_length=256)


class Customer(BaseModel):
    name: Name


class Site(Customer):
    customer: Name
    code: str = Field("", max_length=60)
    logo: str = Field("", max_length=360000)
    gateway_name: str = Field("", max_length=120)
    default_mimic: str | None = None
    location: str = ""
    description: str = ""
    timezone: str = "Asia/Kolkata"
    branding: str = ""

    @model_validator(mode="after")
    def check(self):
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            raise ValueError("Invalid IANA timezone")
        return self


class Device(Customer):
    area: str = Field("", max_length=120)
    site_id: Name
    device_type: str = "PLC"
    protocol: str = "Modbus"
    address: str = ""
    external_id: str = ""
    status: Literal["online", "offline", "warning"] = "offline"
    connector: Literal["none", "modbus_tcp", "opcua"] = "none"
    host: str = ""
    port: int = Field(default=502, ge=1, le=65535)
    unit_id: int = Field(default=1, ge=0, le=255)
    opcua_url: str = ""
    poll_interval_ms: int = Field(default=1000, ge=200, le=86400000)


class Tag(Customer):
    model_config = ConfigDict(allow_inf_nan=False)
    site_id: Name
    device_id: Name
    unit: str = ""
    tag_type: Literal["analog", "digital"] = "analog"
    min_value: float = 0
    max_value: float = 100
    sim_pattern: Literal["sine", "walk", "random", "bool"] = "sine"
    warning_low: float | None = None
    warning_high: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None
    param_name: str = ""
    scale: float = 1
    offset: float = 0
    register_address: int | None = Field(default=None, ge=0, le=65535)
    register_type: Literal["holding", "input", "coil", "discrete"] = "holding"
    register_count: int = Field(default=1, ge=1, le=125)
    opcua_node_id: str = ""
    precision: int = Field(default=2, ge=0, le=6)

    @model_validator(mode="after")
    def check(self):
        limits = [
            x
            for x in (
                self.critical_low,
                self.warning_low,
                self.warning_high,
                self.critical_high,
            )
            if x is not None
        ]
        if self.min_value >= self.max_value or limits != sorted(limits):
            raise ValueError("Check range and limit order")
        return self


class Settings(BaseModel):
    simulator_enabled: bool
    scenario: Literal[
        "normal", "warning", "critical", "offline", "lost", "recovery", "mixed"
    ] = "normal"
