"""End-to-end check of the flash path against the mock EEPROM.

Run from the add-on root:  python3 tests/test_flasher.py
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

TMP = tempfile.mkdtemp(prefix="sigmadsp-test-")
os.environ.update(
    ADAPTER="mock",
    ALLOW_WRITE="true",
    DATA_DIR=TMP,
    EEPROM_SIZE="4096",
    EEPROM_PAGE_SIZE="64",
    EEPROM_WRITE_CYCLE_MS="0",
)

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from adapters import build_adapter  # noqa: E402
from eeprom import Eeprom, EepromConfig  # noqa: E402
import images  # noqa: E402

FAILS = []


def check(label, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}  {label}{(' - ' + detail) if detail and not cond else ''}")
    if not cond:
        FAILS.append(label)


# ---- One shared mock device, so writes persist across requests -------------
CFG = EepromConfig(address=0x50, size=4096, page_size=64, addr_width=2,
                   write_cycle_ms=0)
DEVICE = build_adapter("mock", address=0x50, size=4096, addr_width=2, page_size=64)
main._open_eeprom = lambda: Eeprom(DEVICE, CFG)
DEVICE.close = lambda: None  # keep the shared device alive between calls

client = TestClient(main.app)

# ---- paging: a write that spans several pages must land contiguously -------
payload = bytes((i * 7 + 3) & 0xFF for i in range(300))
ee = Eeprom(DEVICE, CFG)
ee.write(payload, offset=50)   # deliberately starts mid-page
check("multi-page write lands contiguously", ee.read(50, 300) == payload)
ok, off = ee.verify(payload, offset=50)
check("verify agrees", ok and off is None)

# ---- verify reports the first mismatch -------------------------------------
corrupt = bytearray(payload)
corrupt[123] ^= 0xFF
ok, off = ee.verify(bytes(corrupt), offset=50)
check("verify finds first mismatch", (not ok) and off == 50 + 123, f"got {off}")

# ---- oversize image is refused, not truncated -------------------------------
try:
    ee.write(b"\x00" * 5000)
    check("oversize write refused", False)
except ValueError:
    check("oversize write refused", True)

# ---- Intel HEX round-trip ---------------------------------------------------
hex_text = ":0400000001020304F2\n:00000001FF\n"
check("intel hex parses", images._parse_intel_hex(hex_text) == bytes([1, 2, 3, 4]))

# ---- path traversal is refused ----------------------------------------------
lib = Path(TMP) / "images"
lib.mkdir(parents=True, exist_ok=True)
try:
    images.resolve(lib, "../../etc/passwd")
    check("traversal refused", False)
except (ValueError, FileNotFoundError):
    check("traversal refused", True)

# ---- API: status / probe ------------------------------------------------------
r = client.get("/api/status")
check("status 200", r.status_code == 200, r.text[:120])
check("status reports mock adapter", r.json()["adapter"] == "mock")

r = client.get("/api/probe")
check("probe finds the device", r.status_code == 200 and r.json()["present"], r.text[:120])

# ---- API: upload then flash -----------------------------------------------------
image = bytes((i * 13 + 5) & 0xFF for i in range(1000))
r = client.post("/api/images", files={"file": ("fw.bin", image, "application/octet-stream")})
check("upload accepted", r.status_code == 200, r.text[:160])

r = client.post("/api/images", files={"file": ("notes.txt", b"x", "text/plain")})
check("wrong extension refused", r.status_code == 400, r.text[:120])

# confirm=false must not write
r = client.post("/api/flash", json={"image": "fw.bin", "confirm": False})
check("flash without confirm refused", r.status_code == 400, r.text[:120])

# dry run writes nothing
before = bytes(DEVICE.memory)
r = client.post("/api/flash", json={"image": "fw.bin", "dry_run": True, "backup": False})
check("dry run ok", r.status_code == 200 and r.json()["result"] == "dry_run", r.text[:160])
check("dry run changed nothing", bytes(DEVICE.memory) == before)

# the real thing
r = client.post("/api/flash", json={"image": "fw.bin", "confirm": True})
body = r.json()
check("flash ok", r.status_code == 200 and body.get("result") == "ok", r.text[:200])
check("image is on the device", bytes(DEVICE.memory[:1000]) == image)
check("flash made a backup", bool(body.get("backup")), str(body))

# ---- API: backups and restore ---------------------------------------------------
r = client.get("/api/backups")
names = [b["name"] for b in r.json()["backups"]]
check("backup is listed", len(names) >= 1, str(names))

DEVICE.memory[0:4] = b"\xde\xad\xbe\xef"
r = client.post("/api/restore", json={"image": names[0], "confirm": True})
check("restore ok", r.status_code == 200 and r.json()["result"] == "ok", r.text[:200])
check("restore undid the damage", bytes(DEVICE.memory[0:4]) != b"\xde\xad\xbe\xef")

# ---- API: write guard ------------------------------------------------------------
main.SETTINGS.allow_write = False
r = client.post("/api/flash", json={"image": "fw.bin", "confirm": True})
check("flash blocked when writing disabled", r.status_code == 403, r.text[:120])
main.SETTINGS.allow_write = True

# ---- UI serves -------------------------------------------------------------------
r = client.get("/")
check("UI serves", r.status_code == 200 and "SigmaDSP Flasher" in r.text)

r = client.get("/api/dump?offset=0&length=32")
check("hex dump renders", r.status_code == 200 and "000000" in r.text, r.text[:120])

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("all checks passed")
