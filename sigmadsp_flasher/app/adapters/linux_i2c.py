"""Native /dev/i2c-N adapter.

Covers a Pi's own bus and any USB dongle with a kernel driver that presents
an i2c-dev node (the CH341 does). Uses the I2C_RDWR ioctl directly rather
than SMBus helpers, because EEPROM access needs arbitrary-length transfers
and a repeated START, which the SMBus calls cannot express.
"""

from __future__ import annotations

import ctypes
import fcntl
import os

from .base import I2CAdapter, I2CError

I2C_RDWR = 0x0707
I2C_M_RD = 0x0001


class _Msg(ctypes.Structure):
    _fields_ = [
        ("addr", ctypes.c_uint16),
        ("flags", ctypes.c_uint16),
        ("len", ctypes.c_uint16),
        ("buf", ctypes.POINTER(ctypes.c_uint8)),
    ]


class _IoctlData(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(_Msg)), ("nmsgs", ctypes.c_uint32)]


class LinuxI2CAdapter(I2CAdapter):
    name = "linux_i2c"

    def __init__(self, bus: str = "/dev/i2c-1"):
        self.bus = bus
        try:
            self._fd = os.open(bus, os.O_RDWR)
        except OSError as exc:
            raise I2CError(f"cannot open {bus}: {exc}") from exc

    def _transfer(self, msgs: list[_Msg]) -> None:
        arr = (_Msg * len(msgs))(*msgs)
        data = _IoctlData(msgs=arr, nmsgs=len(msgs))
        try:
            fcntl.ioctl(self._fd, I2C_RDWR, data)
        except OSError as exc:
            raise I2CError(f"I2C transfer failed on {self.bus}: {exc}") from exc

    def write(self, address: int, payload: bytes) -> None:
        buf = (ctypes.c_uint8 * max(len(payload), 1))(*payload)
        self._transfer([_Msg(addr=address, flags=0, len=len(payload), buf=buf)])

    def write_read(self, address: int, payload: bytes, read_len: int) -> bytes:
        wbuf = (ctypes.c_uint8 * max(len(payload), 1))(*payload)
        rbuf = (ctypes.c_uint8 * read_len)()
        self._transfer(
            [
                _Msg(addr=address, flags=0, len=len(payload), buf=wbuf),
                _Msg(addr=address, flags=I2C_M_RD, len=read_len, buf=rbuf),
            ]
        )
        return bytes(rbuf)

    def close(self) -> None:
        try:
            os.close(self._fd)
        except OSError:
            pass
