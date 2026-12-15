"""Firmware image library.

Images live on /share so they survive add-on updates and can be dropped in
over Samba, scp or the UI. A raw .bin is the primary format; Intel HEX is
accepted because some SigmaStudio export paths produce it.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

IMAGE_SUFFIXES = {".bin", ".hex", ".eeprom"}


@dataclass
class ImageInfo:
    name: str
    size: int
    sha256: str
    modified: str

    def as_dict(self) -> dict:
        return asdict(self)


def _parse_intel_hex(text: str) -> bytes:
    """Minimal Intel HEX reader (record types 00/01/04 only), enough for the
    linear images these tools emit."""
    out = bytearray()
    base = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or not line.startswith(":"):
            continue
        body = bytes.fromhex(line[1:])
        count, rtype = body[0], body[3]
        addr = int.from_bytes(body[1:3], "big")
        payload = body[4 : 4 + count]
        if (sum(body[:-1]) + body[-1]) & 0xFF:
            raise ValueError(f"bad Intel HEX checksum: {line[:16]}...")
        if rtype == 0x00:
            pos = base + addr
            if pos > len(out):
                out.extend(b"\xff" * (pos - len(out)))
            out[pos : pos + count] = payload
        elif rtype == 0x04:
            base = int.from_bytes(payload, "big") << 16
        elif rtype == 0x01:
            break
    return bytes(out)


_HEXBYTE = re.compile(r"0x([0-9a-fA-F]{1,2})")


def parse_txbuffer(text: str) -> bytes:
    """Best-effort reader for SigmaStudio's TxBuffer_IC_n.dat.

    NOTE: this is the raw download byte stream, not necessarily a self-boot
    EEPROM image - the self-boot format wraps the data in its own headers.
    Offered as a convenience for inspection; always prefer the EEPROM image
    SigmaStudio exports for the E2Prom IC.
    """
    return bytes(int(m.group(1), 16) for m in _HEXBYTE.finditer(text))


def load_image(path: Path) -> bytes:
    data = path.read_bytes()
    if path.suffix.lower() == ".hex":
        return _parse_intel_hex(data.decode("ascii", errors="strict"))
    return data


def describe(path: Path) -> ImageInfo:
    data = load_image(path)
    stat = path.stat()
    return ImageInfo(
        name=path.name,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        modified=datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
    )


def list_images(directory: Path) -> list[ImageInfo]:
    directory.mkdir(parents=True, exist_ok=True)
    found = [
        p for p in sorted(directory.iterdir())
        if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    ]
    out = []
    for p in found:
        try:
            out.append(describe(p))
        except Exception:
            continue
    return out


def resolve(directory: Path, name: str) -> Path:
    """Resolve a requested image name inside the library, refusing anything
    that escapes it - the name arrives from an HTTP request."""
    candidate = (directory / name).resolve()
    root = directory.resolve()
    if root != candidate.parent and root not in candidate.parents:
        raise ValueError("image name escapes the library directory")
    if not candidate.is_file():
        raise FileNotFoundError(name)
    return candidate
