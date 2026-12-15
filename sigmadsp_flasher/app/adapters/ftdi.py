"""FT232H (and friends) adapter via pyftdi.

This is the recommended dongle: cheap, properly supported on Linux, and it
gives a real I2C master rather than a bit-banged approximation.
"""

from __future__ import annotations

from .base import I2CAdapter, I2CError


class FtdiAdapter(I2CAdapter):
    name = "ftdi"

    def __init__(self, url: str = "ftdi://ftdi:232h/1", frequency: int = 100_000):
        try:
            from pyftdi.i2c import I2cController, I2cNackError  # noqa: F401
        except ImportError as exc:  # pragma: no cover - import guard
            raise I2CError("pyftdi is not installed in this image") from exc

        self._nack = I2cNackError
        self._controller = I2cController()
        try:
            self._controller.configure(url, frequency=frequency)
        except Exception as exc:
            raise I2CError(f"cannot open FTDI device {url}: {exc}") from exc

    def _port(self, address: int):
        return self._controller.get_port(address)

    def write(self, address: int, payload: bytes) -> None:
        try:
            self._port(address).write(payload, relax=True)
        except self._nack as exc:
            raise I2CError(f"NAK from 0x{address:02X}") from exc
        except Exception as exc:
            raise I2CError(str(exc)) from exc

    def write_read(self, address: int, payload: bytes, read_len: int) -> bytes:
        try:
            return bytes(self._port(address).exchange(payload, read_len, relax=True))
        except self._nack as exc:
            raise I2CError(f"NAK from 0x{address:02X}") from exc
        except Exception as exc:
            raise I2CError(str(exc)) from exc

    def close(self) -> None:
        try:
            self._controller.terminate()
        except Exception:
            pass
