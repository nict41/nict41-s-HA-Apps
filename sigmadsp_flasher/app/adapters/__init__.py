from __future__ import annotations

from .base import I2CAdapter, I2CError


def build_adapter(kind: str, **kwargs) -> I2CAdapter:
    """Create the configured adapter. Imports are deferred so a missing
    optional dependency only breaks the adapter that needs it."""
    kind = (kind or "mock").lower()
    if kind == "mock":
        from .mock import MockAdapter

        return MockAdapter(
            address=kwargs.get("address", 0x50),
            size=kwargs.get("size", 65536),
            addr_width=kwargs.get("addr_width", 2),
            page_size=kwargs.get("page_size", 128),
        )
    if kind == "linux_i2c":
        from .linux_i2c import LinuxI2CAdapter

        return LinuxI2CAdapter(bus=kwargs.get("bus", "/dev/i2c-1"))
    if kind == "ftdi":
        from .ftdi import FtdiAdapter

        return FtdiAdapter(
            url=kwargs.get("url", "ftdi://ftdi:232h/1"),
            frequency=kwargs.get("frequency", 100_000),
        )
    raise I2CError(f"unknown adapter '{kind}'")


__all__ = ["I2CAdapter", "I2CError", "build_adapter"]
