"""Add-on configuration, read from the environment the s6 run script exports.

Every bound is enforced here rather than in the UI, because the HTTP API
(and so anything driving it) bypasses the UI entirely.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from eeprom import EepromConfig


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw, 0)
    except ValueError:
        return default


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


@dataclass
class Settings:
    adapter: str
    i2c_bus: str
    ftdi_url: str
    i2c_frequency: int
    eeprom: EepromConfig
    images_dir: Path
    backups_dir: Path
    allow_write: bool
    log_level: str

    @classmethod
    def from_env(cls) -> "Settings":
        base = Path(os.environ.get("DATA_DIR", "/share/sigmadsp"))
        return cls(
            adapter=os.environ.get("ADAPTER", "mock").strip() or "mock",
            i2c_bus=os.environ.get("I2C_BUS", "/dev/i2c-1").strip(),
            ftdi_url=os.environ.get("FTDI_URL", "ftdi:///1").strip(),
            i2c_frequency=_int("I2C_FREQUENCY", 100_000),
            eeprom=EepromConfig(
                address=_int("EEPROM_ADDRESS", 0x50),
                size=_int("EEPROM_SIZE", 65536),
                page_size=_int("EEPROM_PAGE_SIZE", 128),
                addr_width=_int("EEPROM_ADDR_WIDTH", 2),
                write_cycle_ms=_int("EEPROM_WRITE_CYCLE_MS", 5),
            ),
            images_dir=base / "images",
            backups_dir=base / "backups",
            allow_write=_bool("ALLOW_WRITE", False),
            log_level=os.environ.get("LOG_LEVEL", "info").strip().lower(),
        )

    def adapter_kwargs(self) -> dict:
        if self.adapter == "linux_i2c":
            return {"bus": self.i2c_bus}
        if self.adapter == "ftdi":
            return {"url": self.ftdi_url, "frequency": self.i2c_frequency}
        if self.adapter == "mock":
            return {
                "address": self.eeprom.address,
                "size": self.eeprom.size,
                "addr_width": self.eeprom.addr_width,
                "page_size": self.eeprom.page_size,
            }
        return {}
