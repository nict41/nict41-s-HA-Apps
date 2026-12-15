"""I2C transport abstraction.

The EEPROM layer builds memory-address prefixes and handles paging; an
adapter only has to move bytes on the wire. Keeping the split here means
adding a new USB-I2C dongle is one small file, not a rewrite.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class I2CError(RuntimeError):
    """Any transport-level failure (no device, NAK, cable pulled, ...)."""


class I2CAdapter(ABC):
    name: str = "base"

    @abstractmethod
    def write(self, address: int, payload: bytes) -> None:
        """Single I2C write transaction."""

    @abstractmethod
    def write_read(self, address: int, payload: bytes, read_len: int) -> bytes:
        """Write then repeated-START read, as EEPROM random reads require."""

    def probe(self, address: int) -> bool:
        """True if something ACKs at this address."""
        try:
            self.write(address, b"")
            return True
        except I2CError:
            return False

    def close(self) -> None:
        pass
