"""In-memory EEPROM, so the whole flash/verify path can be exercised with no
hardware attached. Used by the test suite and handy for trying the UI."""

from __future__ import annotations

from .base import I2CAdapter, I2CError


class MockAdapter(I2CAdapter):
    name = "mock"

    def __init__(self, address: int = 0x50, size: int = 65536,
                 addr_width: int = 2, page_size: int = 128):
        self.address = address
        self.addr_width = addr_width
        self.page_size = page_size
        self.memory = bytearray(b"\xff" * size)

    def _split(self, payload: bytes) -> tuple[int, bytes]:
        if len(payload) < self.addr_width:
            raise I2CError("payload shorter than the memory address width")
        offset = int.from_bytes(payload[: self.addr_width], "big")
        return offset, payload[self.addr_width :]

    def write(self, address: int, payload: bytes) -> None:
        if address != self.address:
            raise I2CError(f"no device at 0x{address:02X}")
        if not payload:
            return
        offset, data = self._split(payload)
        if offset + len(data) > len(self.memory):
            raise I2CError("write past end of device")
        # Real parts wrap within the page rather than carrying into the
        # next one. Reproducing that here means a paging bug shows up in
        # the mock instead of only on hardware.
        page = offset // self.page_size
        for i, byte in enumerate(data):
            pos = offset + i
            if pos // self.page_size != page:
                pos = page * self.page_size + (pos % self.page_size)
            self.memory[pos] = byte

    def write_read(self, address: int, payload: bytes, read_len: int) -> bytes:
        if address != self.address:
            raise I2CError(f"no device at 0x{address:02X}")
        offset = int.from_bytes(payload[: self.addr_width], "big") if payload else 0
        return bytes(self.memory[offset : offset + read_len])
