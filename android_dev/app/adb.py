import base64
import re
import subprocess
import time
import uuid
from io import BytesIO
from PIL import Image
from config import PULLS, SCREENSHOTS, TESTDATA
import process

HOST_PORT = re.compile(r"^(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\]):[0-9]{1,5}$")
# A device path for adb_pull: no spaces or shell characters, no "..".
REMOTE_PATH = re.compile(r"^[A-Za-z0-9_./@+=,-]{1,512}$")
MAX_PULL_BYTES = 200 * 1024 * 1024
PKG = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+$")
# adb exits 0 for all of these.
FAILURE_MARKERS = ("failure", "failed", "error:", "cannot connect", "unable to connect", "monkey aborted")


def run(args, timeout=30, check=True):
    try:
        p = process.run(["adb", *map(str, args)], timeout=timeout, max_bytes=1024 * 1024)
    except FileNotFoundError as exc:
        raise RuntimeError("adb is unavailable until Android SDK setup installs platform-tools; enable the licence option and run sdk_setup") from exc
    out = p.stdout.strip()
    lowered = out.lower()
    false_success = any(marker in lowered for marker in FAILURE_MARKERS)
    if check and (p.returncode or false_success):
        raise RuntimeError(f"adb exited {p.returncode}: {out[-4000:]}")
    return out


def devices():
    try: out = run(["devices", "-l"], check=False)
    except RuntimeError: return []
    # `-l` pads columns with spaces, and daemon startup notices can precede the header.
    return [line for line in out.splitlines() if line.split()[1:2] == ["device"]]


def select(device=None):
    found = devices()
    if device:
        if not any(row.split()[0] == device for row in found): raise ValueError(f"Device {device!r} is not connected. Connected: {found}")
        return device
    if len(found) != 1: raise ValueError(f"Expected exactly one connected device; found {len(found)}: {found}")
    return found[0].split()[0]


def target_args(device=None): return ["-s", select(device)]


def device_run(device, args, timeout=30, check=True):
    return run([*target_args(device), *args], timeout=timeout, check=check)


def device_subprocess(device, args, timeout=30, **kwargs):
    try: return process.run(["adb", *target_args(device), *args], timeout=timeout, **kwargs)
    except FileNotFoundError as exc:
        raise RuntimeError("adb is unavailable until Android SDK setup installs platform-tools; enable the licence option and run sdk_setup") from exc


def pair(host_port, code):
    validate_host_port(host_port)
    return run(["pair", host_port, code], timeout=60)


def connect(host_port):
    validate_host_port(host_port)
    return run(["connect", host_port], timeout=60)


def validate_host_port(value):
    if not HOST_PORT.fullmatch(value): raise ValueError("Expected host:port")
    port = int(value.rsplit(":", 1)[1])
    if not 1 <= port <= 65535: raise ValueError("Port must be between 1 and 65535")


def input_escape(text):
    # adb's remote shell tokenizes its command; percent-encode whitespace and shell metacharacters.
    return re.sub(r"([^A-Za-z0-9_.,@%+=:-])", lambda m: "%s" if m.group(1).isspace() else "\\" + m.group(1), text)


def type_text(device, text, chunk=5, pause=0.4):
    """Types text a few letters at a time. One long burst of injected keys races the on-screen keyboard's
    half-typed word in Compose text fields, which then drops the letters after it ("Cheung C")."""
    raw = text.replace("%s", " ")
    parts = [raw[i:i + chunk] for i in range(0, len(raw), chunk)] or [""]
    out = []
    for number, part in enumerate(parts):
        if number: time.sleep(pause)
        out.append(device_run(device, ["shell", "input", "text", input_escape(part)]))
    return "\n".join(o for o in out if o and o.strip())


def screenshot(device=None):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    filename = f"screen-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000000:06d}.png"
    path = SCREENSHOTS / filename
    try:
        with path.open("wb") as output:
            data = subprocess.run(["adb", *target_args(device), "exec-out", "screencap", "-p"], stdout=output, stderr=subprocess.PIPE, timeout=30)
    except FileNotFoundError as exc:
        path.unlink(missing_ok=True)
        raise RuntimeError("adb is unavailable until Android SDK setup installs platform-tools; enable the licence option and run sdk_setup") from exc
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if data.returncode:
        path.unlink(missing_ok=True)
        raise RuntimeError(data.stderr.decode(errors="replace")[-2000:])
    with Image.open(path) as im:
        width, height = im.size
        im.thumbnail((1280, 1280))
        scale = round(width / im.size[0], 3)
        buf = BytesIO(); im.save(buf, format="PNG")
    for old in sorted(SCREENSHOTS.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[50:]: old.unlink()
    return {"path": str(path), "data": base64.b64encode(buf.getvalue()).decode(), "width": width, "height": height, "scale": scale}


BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")


def find_nodes(xml, text, exact=False):
    """Nodes of a uiautomator dump whose text or content-desc matches, as dicts with label, centre and enabled.
    A label inside a node that can't be clicked is matched too: the tap at its centre reaches the clickable parent."""
    import xml.etree.ElementTree as ET
    want = text.strip().lower()
    try: root = ET.fromstring(xml)
    except ET.ParseError: return [], []
    found, seen = [], []
    for node in root.iter("node"):
        for attr in ("text", "content-desc"):
            label = (node.get(attr) or "").strip()
            if not label: continue
            seen.append(label)
            hit = label.lower() == want if exact else want in label.lower()
            m = BOUNDS.fullmatch(node.get("bounds") or "")
            if hit and m:
                x1, y1, x2, y2 = map(int, m.groups())
                if x2 > x1 and y2 > y1:
                    found.append({"label": label, "x": (x1 + x2) // 2, "y": (y1 + y2) // 2, "enabled": node.get("enabled") != "false"})
                break
    return found, seen


def _dump(device):
    remote = f"/sdcard/android_dev_tap_{uuid.uuid4().hex}.xml"
    try:
        # uiautomator can crash on exit after writing the file (exit 139), so read it whatever the exit code.
        device_subprocess(device, ["shell", "uiautomator", "dump", remote], 30, max_bytes=4000)
        return device_subprocess(device, ["shell", "cat", remote], 30, max_bytes=400000).stdout
    finally:
        try: device_run(device, ["shell", "rm", "-f", remote], 10, False)
        except Exception: pass


def tap_text(device, text, exact=False, index=0, wait_seconds=10, long=False):
    deadline = time.time() + wait_seconds
    seen = []
    while True:
        found, seen = find_nodes(_dump(device), text, exact)
        # An exact match beats a partial one: "Not sure" means the button, not "Starting on not sure: change".
        found.sort(key=lambda n: n["label"].strip().lower() != text.strip().lower())
        ready = [n for n in found if n["enabled"]]
        if len(ready) > index:
            n = ready[index]
            if long: device_run(device, ["shell", "input", "swipe", str(n["x"]), str(n["y"]), str(n["x"]), str(n["y"]), "800"])
            else: device_run(device, ["shell", "input", "tap", str(n["x"]), str(n["y"])])
            return {"tapped": n["label"], "x": n["x"], "y": n["y"], "matches": len(ready)}
        if time.time() >= deadline:
            return {"error": f"No enabled element matching {text!r}" + (f" (found {len(ready)}, index {index})" if ready else ""),
                    "visible": list(dict.fromkeys(seen))[:60]}
        time.sleep(1)


PUSH_DIRS = ("/data/local/tmp/", "/sdcard/")


def push(local, remote, device=None):
    """Copy a file from /share/android_dev/testdata onto the device, into /data/local/tmp/ or /sdcard/ only."""
    root = TESTDATA.resolve()
    try: src = (TESTDATA / local).resolve(strict=True)
    except (OSError, RuntimeError) as exc: raise ValueError("No such file in the testdata folder") from exc
    if root not in src.parents or not src.is_file(): raise ValueError(f"Source must be a file inside {TESTDATA}")
    if src.stat().st_size > 50 * 1024 * 1024: raise ValueError("File is larger than 50 MB")
    if not REMOTE_PATH.fullmatch(remote) or ".." in remote.split("/") or not remote.startswith(PUSH_DIRS) or remote.endswith("/"):
        raise ValueError("Device path must be a file under /data/local/tmp/ or /sdcard/")
    out = subprocess.run(["adb", *target_args(device), "push", str(src), remote], capture_output=True, text=True, timeout=120)
    if out.returncode: raise RuntimeError((out.stderr or out.stdout)[-2000:])
    return {"pushed": str(src), "to": remote, "size": src.stat().st_size}


def pull(remote, device=None, package=None):
    """Copy one file off the device into PULLS. With [package], read it as that (debuggable) app via run-as, so its
    private files work: a relative path is inside the app's data directory, e.g. files/debug.log."""
    if not REMOTE_PATH.fullmatch(remote) or ".." in remote.split("/"): raise ValueError("Invalid device path")
    if package and not PKG.fullmatch(package): raise ValueError("Invalid Android package name")
    if not package and not remote.startswith("/"): raise ValueError("Device path must be absolute unless package is given")
    PULLS.mkdir(parents=True, exist_ok=True)
    base = re.sub(r"[^A-Za-z0-9_.-]", "_", remote.rstrip("/").rsplit("/", 1)[-1]) or "file"
    path = PULLS / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000000:06d}-{base}"
    reader = ["run-as", package, "cat", remote] if package else ["cat", remote]
    size = 0
    try:
        with path.open("wb") as output:
            proc = subprocess.Popen(["adb", *target_args(device), "exec-out", *reader], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                while chunk := proc.stdout.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_PULL_BYTES: raise RuntimeError(f"File is larger than {MAX_PULL_BYTES // (1024 * 1024)} MB")
                    output.write(chunk)
                err = proc.stderr.read().decode(errors="replace")
                code = proc.wait(timeout=120)
            finally:
                if proc.poll() is None:
                    proc.kill(); proc.wait()
    except FileNotFoundError as exc:
        path.unlink(missing_ok=True)
        raise RuntimeError("adb is unavailable until Android SDK setup installs platform-tools; enable the licence option and run sdk_setup") from exc
    except Exception:
        path.unlink(missing_ok=True)
        raise
    # exec-out sends the device's error text down stdout, so a failed cat or run-as arrives as a short "cat: ..." file.
    head = path.read_bytes()[:300].decode(errors="replace") if size <= 300 else ""
    if code or head.startswith(("cat:", "run-as:", "/system/bin/sh:")):
        path.unlink(missing_ok=True)
        raise RuntimeError((err or head or f"adb exited {code}").strip()[-2000:])
    for old in sorted((p for p in PULLS.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)[100:]:
        old.unlink()
    return {"path": str(path), "size": size}
