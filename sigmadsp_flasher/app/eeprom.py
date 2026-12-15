"""24Cxx-style EEPROM access: paging, ack-polling, verify.

The ADAU145x self-boots by reading its program and parameter data out of
this EEPROM at power-up, so a correct image here is the whole job - there
is no runtime link to the DSP once it has booted.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional

from adapters import I2CAdapter, I2CError

# Keep single reads well inside any adapter's transfer limit.
READ_CHUNK = 128


@dataclass
class EepromConfig:
    address: int = 0x50
    size: int = 65536
    page_size: int = 128
    addr_width: int = 2
    write_cycle_ms: int = 5


class Eeprom:
    def __init__(self, adapter: I2CAdapter, config: EepromConfig):
        self.adapter = adapter
        self.config = config

    # -- helpers ---------------------------------------------------------
    def _addr_bytes(self, offset: int) -> bytes:
        return offset.to_bytes(self.config.addr_width, "big")

    def _wait_ready(self, timeout_ms: int = 200) -> None:
        """Ack-polling: after a page write the device NAKs until its internal
        write cycle finishes. Polling is far quicker than always sleeping the
        worst-case time, but we fall back to a sleep if the adapter cannot
        distinguish a NAK."""
        deadline = time.monotonic() + timeout_ms / 1000.0
        while time.monotonic() < deadline:
            try:
                self.adapter.write(self.config.address, b"")
                return
            except I2CError:
                time.sleep(0.001)
        time.sleep(self.config.write_cycle_ms / 1000.0)

    # -- operations ------------------------------------------------------
    def read(self, offset: int = 0, length: Optional[int] = None,
             progress: Optional[Callable[[int, int], None]] = None) -> bytes:
        length = self.config.size - offset if length is None else length
        if offset + length > self.config.size:
            raise ValueError("read past end of device")
        out = bytearray()
        while len(out) < length:
            chunk = min(READ_CHUNK, length - len(out))
            pos = offset + len(out)
            out += self.adapter.write_read(
                self.config.address, self._addr_bytes(pos), chunk
            )
            if progress:
                progress(len(out), length)
        return bytes(out)

    def write(self, data: bytes, offset: int = 0,
              progress: Optional[Callable[[int, int], None]] = None) -> None:
        if offset + len(data) > self.config.size:
            raise ValueError(
                f"image is {len(data)} bytes, which does not fit in a "
                f"{self.config.size}-byte device at offset {offset}"
            )
        written = 0
        while written < len(data):
            pos = offset + written
            # Never cross a page boundary: the device wraps within the page
            # rather than carrying into the next one, which silently corrupts.
            room = self.config.page_size - (pos % self.config.page_size)
            chunk = data[written : written + min(room, len(data) - written)]
            self.adapter.write(self.config.address, self._addr_bytes(pos) + chunk)
            self._wait_ready()
            written += len(chunk)
            if progress:
                progress(written, len(data))

    def verify(self, data: bytes, offset: int = 0,
               progress: Optional[Callable[[int, int], None]] = None
               ) -> tuple[bool, Optional[int]]:
        """Read back and compare. Returns (ok, first mismatching offset)."""
        read_back = self.read(offset, len(data), progress)
        if read_back == data:
            return True, None
        for i, (a, b) in enumerate(zip(read_back, data)):
            if a != b:
                return False, offset + i
        return False, offset + min(len(read_back), len(data))
