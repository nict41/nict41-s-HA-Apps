"""SigmaDSP Flasher - FastAPI app served behind Home Assistant Ingress.

Scope is deliberately narrow: this writes a self-boot image to the EEPROM
that an ADAU145x reads at power-up. It does not talk to the DSP at runtime,
and it has no opinion about what the DSP does once it has booted.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

import images
from adapters import build_adapter, I2CError
from config import Settings
from eeprom import Eeprom
from ha import set_state

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(message)s")
LOG = logging.getLogger("sigmadsp")

SETTINGS = Settings.from_env()
LOG.setLevel(getattr(logging, SETTINGS.log_level.upper(), logging.INFO))

app = FastAPI(title="SigmaDSP Flasher", docs_url=None, redoc_url=None)

# One flash at a time, always. Two concurrent writers to one EEPROM leaves an
# image that is neither of them, and the DSP will not boot from it.
FLASH_LOCK = asyncio.Lock()

STATUS: dict = {
    "last_action": None,
    "last_result": None,
    "last_image": None,
    "last_time": None,
    "progress": None,
}


def _open_eeprom() -> Eeprom:
    adapter = build_adapter(SETTINGS.adapter, **SETTINGS.adapter_kwargs())
    return Eeprom(adapter, SETTINGS.eeprom)


def _stamp(action: str, result: str, image: Optional[str] = None) -> None:
    STATUS.update(
        last_action=action,
        last_result=result,
        last_image=image,
        last_time=datetime.now(timezone.utc).isoformat(),
    )


async def _publish(result: str, image: Optional[str] = None) -> None:
    await set_state(
        "sensor.sigmadsp_flasher",
        result,
        {
            "friendly_name": "SigmaDSP Flasher",
            "icon": "mdi:chip",
            "adapter": SETTINGS.adapter,
            "image": image,
            "eeprom_address": hex(SETTINGS.eeprom.address),
            "eeprom_size": SETTINGS.eeprom.size,
            "write_enabled": SETTINGS.allow_write,
            "last_time": STATUS["last_time"],
        },
    )


# ---------------------------------------------------------------- models
class FlashRequest(BaseModel):
    image: str = Field(..., description="Image file name within the library")
    confirm: bool = Field(
        False, description="Must be true to actually write; guards the API"
    )
    dry_run: bool = Field(False, description="Validate and back up, but do not write")
    backup: bool = Field(True, description="Dump current contents before writing")
    verify: bool = Field(True, description="Read back and compare after writing")


# ---------------------------------------------------------------- routes
@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "adapter": SETTINGS.adapter, "write_enabled": SETTINGS.allow_write}


@app.get("/api/status")
async def status() -> dict:
    return {
        "adapter": SETTINGS.adapter,
        "write_enabled": SETTINGS.allow_write,
        "eeprom": {
            "address": hex(SETTINGS.eeprom.address),
            "size": SETTINGS.eeprom.size,
            "page_size": SETTINGS.eeprom.page_size,
            "addr_width": SETTINGS.eeprom.addr_width,
        },
        "images_dir": str(SETTINGS.images_dir),
        "backups_dir": str(SETTINGS.backups_dir),
        "busy": FLASH_LOCK.locked(),
        **STATUS,
    }


@app.get("/api/probe")
async def probe() -> dict:
    """Confirm something ACKs at the configured address before trusting any
    of the rest of this."""
    try:
        ee = _open_eeprom()
        present = ee.adapter.probe(SETTINGS.eeprom.address)
        sample = ee.read(0, 16) if present else b""
        ee.adapter.close()
    except I2CError as exc:
        raise HTTPException(503, f"I2C error: {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, str(exc)) from exc
    return {
        "present": present,
        "address": hex(SETTINGS.eeprom.address),
        "first_bytes": sample.hex(),
    }


@app.get("/api/images")
async def list_images() -> dict:
    return {"images": [i.as_dict() for i in images.list_images(SETTINGS.images_dir)]}


@app.post("/api/images")
async def upload_image(file: UploadFile = File(...)) -> dict:
    name = Path(file.filename or "").name
    if not name or Path(name).suffix.lower() not in images.IMAGE_SUFFIXES:
        raise HTTPException(
            400, f"expected one of {sorted(images.IMAGE_SUFFIXES)}"
        )
    SETTINGS.images_dir.mkdir(parents=True, exist_ok=True)
    target = SETTINGS.images_dir / name
    target.write_bytes(await file.read())
    return images.describe(target).as_dict()


@app.get("/api/backups")
async def list_backups() -> dict:
    SETTINGS.backups_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(SETTINGS.backups_dir.iterdir(), reverse=True):
        if p.is_file():
            out.append({"name": p.name, "size": p.stat().st_size})
    return {"backups": out}


@app.post("/api/backup")
async def backup() -> dict:
    if FLASH_LOCK.locked():
        raise HTTPException(409, "a flash is already in progress")
    async with FLASH_LOCK:
        return await asyncio.to_thread(_do_backup)


def _do_backup() -> dict:
    SETTINGS.backups_dir.mkdir(parents=True, exist_ok=True)
    ee = _open_eeprom()
    try:
        data = ee.read()
    finally:
        ee.adapter.close()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = SETTINGS.backups_dir / f"eeprom-{stamp}.bin"
    path.write_bytes(data)
    _stamp("backup", "ok", path.name)
    return {
        "name": path.name,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


@app.post("/api/flash")
async def flash(req: FlashRequest) -> JSONResponse:
    if not SETTINGS.allow_write and not req.dry_run:
        raise HTTPException(
            403,
            "writing is disabled; turn on 'allow_write' in the add-on "
            "configuration to enable it",
        )
    if not req.confirm and not req.dry_run:
        raise HTTPException(400, "set confirm=true to write to the EEPROM")
    if FLASH_LOCK.locked():
        raise HTTPException(409, "a flash is already in progress")
    async with FLASH_LOCK:
        try:
            result = await asyncio.to_thread(_do_flash, req)
        except I2CError as exc:
            _stamp("flash", f"i2c error: {exc}", req.image)
            await _publish("error", req.image)
            raise HTTPException(503, f"I2C error: {exc}") from exc
        except (ValueError, FileNotFoundError) as exc:
            _stamp("flash", f"rejected: {exc}", req.image)
            raise HTTPException(400, str(exc)) from exc
    await _publish(result["result"], req.image)
    return JSONResponse(result)


def _do_flash(req: FlashRequest) -> dict:
    path = images.resolve(SETTINGS.images_dir, req.image)
    data = images.load_image(path)
    if len(data) > SETTINGS.eeprom.size:
        raise ValueError(
            f"{path.name} is {len(data)} bytes but the configured EEPROM "
            f"holds {SETTINGS.eeprom.size}"
        )
    steps: list[str] = []
    backup_name = None

    if req.backup:
        backup_name = _do_backup()["name"]
        steps.append(f"backed up current contents to {backup_name}")

    if req.dry_run:
        _stamp("flash", "dry run", path.name)
        steps.append(f"dry run: would write {len(data)} bytes, nothing written")
        return {
            "result": "dry_run",
            "image": path.name,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "backup": backup_name,
            "steps": steps,
        }

    ee = _open_eeprom()
    try:
        def on_write(done: int, total: int) -> None:
            STATUS["progress"] = {"phase": "write", "done": done, "total": total}

        ee.write(data, progress=on_write)
        steps.append(f"wrote {len(data)} bytes")

        if req.verify:
            def on_verify(done: int, total: int) -> None:
                STATUS["progress"] = {"phase": "verify", "done": done, "total": total}

            ok, offset = ee.verify(data, progress=on_verify)
            if not ok:
                _stamp("flash", f"verify failed at 0x{offset:04X}", path.name)
                steps.append(f"verify FAILED - first mismatch at 0x{offset:04X}")
                return {
                    "result": "verify_failed",
                    "image": path.name,
                    "bytes": len(data),
                    "mismatch_offset": offset,
                    "backup": backup_name,
                    "steps": steps,
                }
            steps.append("verified by read-back")
    finally:
        STATUS["progress"] = None
        ee.adapter.close()

    _stamp("flash", "ok", path.name)
    steps.append("power cycle the board to boot the new image")
    return {
        "result": "ok",
        "image": path.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "backup": backup_name,
        "steps": steps,
    }


@app.post("/api/restore")
async def restore(req: FlashRequest) -> JSONResponse:
    """Write a previously captured backup back to the device. Same guards as
    a flash - a rollback is still a write."""
    if not SETTINGS.allow_write:
        raise HTTPException(403, "writing is disabled in the add-on configuration")
    if not req.confirm:
        raise HTTPException(400, "set confirm=true to write to the EEPROM")
    if FLASH_LOCK.locked():
        raise HTTPException(409, "a flash is already in progress")
    async with FLASH_LOCK:
        try:
            path = images.resolve(SETTINGS.backups_dir, req.image)
            data = path.read_bytes()
            result = await asyncio.to_thread(_write_and_verify, data, path.name)
        except I2CError as exc:
            raise HTTPException(503, f"I2C error: {exc}") from exc
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(400, str(exc)) from exc
    await _publish(result["result"], path.name)
    return JSONResponse(result)


def _write_and_verify(data: bytes, name: str) -> dict:
    ee = _open_eeprom()
    try:
        ee.write(data)
        ok, offset = ee.verify(data)
    finally:
        ee.adapter.close()
    if not ok:
        _stamp("restore", f"verify failed at 0x{offset:04X}", name)
        return {"result": "verify_failed", "image": name, "mismatch_offset": offset}
    _stamp("restore", "ok", name)
    return {"result": "ok", "image": name, "bytes": len(data)}


@app.get("/api/dump")
async def dump(offset: int = 0, length: int = 256) -> PlainTextResponse:
    """Hex dump, for checking that an image actually landed."""
    length = max(1, min(length, 4096))
    try:
        ee = _open_eeprom()
        try:
            data = ee.read(offset, length)
        finally:
            ee.adapter.close()
    except I2CError as exc:
        raise HTTPException(503, f"I2C error: {exc}") from exc
    lines = []
    for i in range(0, len(data), 16):
        row = data[i : i + 16]
        hexpart = " ".join(f"{b:02x}" for b in row).ljust(47)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
        lines.append(f"{offset + i:06x}  {hexpart}  |{text}|")
    return PlainTextResponse("\n".join(lines))


UI = (Path(__file__).parent / "static" / "index.html")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return HTMLResponse(UI.read_text(encoding="utf-8"))
