"""Fast screen reads: a tiny instrumentation APK (uihelper/) holds one UiAutomation connection on the device and
serves the accessibility tree on 127.0.0.1, reached through `adb forward`. A fresh `uiautomator dump` costs ~2 s
of process start-up per call; this answers in ~0.1 s.

The APK is built here on first use straight from build-tools (aapt2, javac, d8, apksigner: no Gradle, no job
slot), cached by source hash, installed when the device has another version, and started on demand. It exits
after IDLE_SECONDS without a request, or when stop() is called, so instrumented tests can have UiAutomation."""
import hashlib
import json
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

import adb
from config import ANDROID_HOME, DATA

SRC = Path(__file__).parent / "uihelper"
OUT = DATA / "uihelper"
PACKAGE = "com.nicholastoo.uihelper"
DEVICE_PORT = 7912
IDLE_SECONDS = 120
_lock = threading.Lock()
_running = {}  # device serial -> {"port": host port, "token": str}


def source_hash():
    h = hashlib.sha256()
    for f in sorted(SRC.iterdir()):
        h.update(f.name.encode()); h.update(f.read_bytes())
    return h.hexdigest()[:12]


def _newest(paths):
    def key(p): return [int(x) if x.isdigit() else 0 for x in re.split(r"[.-]", p.name.replace("android-", ""))]
    found = sorted((p for p in paths if p.exists()), key=key)
    return found[-1] if found else None


def _run(args, cwd=None):
    p = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, timeout=300)
    if p.returncode: raise RuntimeError(f"{Path(str(args[0])).name} failed: {(p.stderr or p.stdout)[-2000:]}")
    return p.stdout


def build():
    """Return the helper APK path, building it if this source version has not been built yet."""
    version = source_hash()
    apk = OUT / f"uihelper-{version}.apk"
    if apk.exists(): return apk, version
    tools = _newest((ANDROID_HOME / "build-tools").glob("*"))
    platform = _newest(p.parent for p in (ANDROID_HOME / "platforms").glob("*/android.jar"))
    if not tools or not platform:
        raise RuntimeError("UI helper needs Android build-tools and a platform in the SDK: run any Gradle build once, then retry")
    jar = platform / "android.jar"
    OUT.mkdir(parents=True, exist_ok=True)
    keystore = OUT / "helper.keystore"
    if not keystore.exists():
        _run(["keytool", "-genkeypair", "-keystore", keystore, "-storepass", "uihelper", "-keypass", "uihelper", "-alias", "uihelper",
              "-keyalg", "RSA", "-keysize", "2048", "-validity", "36500", "-dname", "CN=android-dev UI helper"])
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tmp = Path(tmp)
        (tmp / "classes").mkdir(); (tmp / "dex").mkdir()
        _run([tools / "aapt2", "link", "-o", tmp / "base.apk", "-I", jar, "--manifest", SRC / "AndroidManifest.xml",
              "--min-sdk-version", "26", "--target-sdk-version", "34",
              "--version-code", str(int(version[:7], 16)), "--version-name", version])
        _run(["javac", "-source", "11", "-target", "11", "-nowarn", "-Xlint:-options", "-classpath", jar,
              "-d", tmp / "classes", *sorted(SRC.glob("*.java"))])
        _run([tools / "d8", "--release", "--min-api", "26", "--lib", jar, "--output", tmp / "dex",
              *sorted((tmp / "classes").rglob("*.class"))])
        with zipfile.ZipFile(tmp / "base.apk", "a") as z: z.write(tmp / "dex" / "classes.dex", "classes.dex")
        _run([tools / "zipalign", "-f", "4", tmp / "base.apk", tmp / "aligned.apk"])
        _run([tools / "apksigner", "sign", "--ks", keystore, "--ks-pass", "pass:uihelper", "--key-pass", "pass:uihelper",
              "--ks-key-alias", "uihelper", "--out", tmp / "signed.apk", tmp / "aligned.apk"])
        shutil.move(tmp / "signed.apk", apk)
    for old in OUT.glob("uihelper-*.apk"):
        if old != apk: old.unlink(missing_ok=True)
    return apk, version


def _installed_version(serial):
    out = adb.device_run(serial, ["shell", "dumpsys", "package", PACKAGE], 20, False)
    m = re.search(r"versionName=(\S+)", out)
    return m.group(1) if m else None


def _install(serial, apk):
    out = adb.run(["-s", serial, "install", "-r", "-t", str(apk)], timeout=120, check=False)
    if "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in out or "signatures do not match" in out.lower():
        adb.device_run(serial, ["uninstall", PACKAGE], 60, False)
        out = adb.run(["-s", serial, "install", "-t", str(apk)], timeout=120, check=False)
    if "Success" not in out: raise RuntimeError(f"UI helper install failed: {out[-1000:]}")


def _get(state, path, timeout=10):
    url = f"http://127.0.0.1:{state['port']}{path}{'&' if '?' in path else '?'}t={state['token']}"
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _forward(serial):
    port = adb.run(["-s", serial, "forward", "tcp:0", f"tcp:{DEVICE_PORT}"], timeout=20).strip().splitlines()[-1]
    if not port.isdigit(): raise RuntimeError(f"adb forward failed: {port}")
    return int(port)


def _start(serial):
    apk, version = build()
    if _installed_version(serial) != version: _install(serial, apk)
    adb.device_run(serial, ["shell", "am", "force-stop", PACKAGE], 20, False)
    state = {"port": _forward(serial), "token": secrets.token_hex(16)}
    # `am instrument -w` must stay alive: its process owns the UiAutomation connection the helper uses.
    command = (f"nohup am instrument -w -e port {DEVICE_PORT} -e idle {IDLE_SECONDS} -e token {state['token']} "
               f"{PACKAGE}/.Server >/dev/null 2>&1 &")
    adb.device_run(serial, ["shell", command], 20, False)
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            if _get(state, "/ping", 2).get("ok"): return state
        except Exception:
            time.sleep(0.3)
    raise RuntimeError("UI helper did not start (another test may hold UiAutomation)")


def nodes(device=None, idle_ms=300):
    """The visible screen as {"windows": [...]} straight from the helper, starting it if needed."""
    serial = adb.select(device)
    with _lock:
        state = _running.get(serial)
        if state:
            try: return _get(state, f"/nodes?idle={idle_ms}")
            except Exception: _running.pop(serial, None)
        state = _start(serial)
        _running[serial] = state
        return _get(state, f"/nodes?idle={idle_ms}")


def stop(device=None):
    """Free UiAutomation (for instrumented tests). Safe to call when the helper is not running."""
    try: serial = adb.select(device)
    except Exception: return False
    with _lock:
        state = _running.pop(serial, None)
        if state:
            try: _get(state, "/quit", 3)
            except Exception: pass
        try: adb.device_run(serial, ["shell", "am", "force-stop", PACKAGE], 20, False)
        except Exception: pass
    return bool(state)


def forget(device=None):
    """Drop what we know about a device's helper (after an emulator reset replaced the device state)."""
    try: _running.pop(adb.select(device), None)
    except Exception: pass


def stop_all():
    for serial in list(_running): stop(serial)
