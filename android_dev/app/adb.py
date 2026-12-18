import base64
import json
import logging
import re
import subprocess
import time
import uuid
from io import BytesIO
from PIL import Image
from config import PULLS, SCREENSHOTS, TESTDATA, UI_HELPER
import process

log = logging.getLogger("android_dev")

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


def screenshot(device=None, max_size=1280):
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
        im.thumbnail((max_size, max_size))
        scale = round(width / im.size[0], 3)
        buf = BytesIO(); im.save(buf, format="PNG")
    for old in sorted(SCREENSHOTS.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[50:]: old.unlink()
    return {"path": str(path), "data": base64.b64encode(buf.getvalue()).decode(), "width": width, "height": height, "scale": scale}


BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
SYSTEM_WINDOW = 3  # AccessibilityWindowInfo.TYPE_SYSTEM: status bar, navigation bar, notification shade
KEYBOARD_WINDOW = 2


def _node(text="", desc="", hint="", rid="", cls="", bounds=(0, 0, 0, 0), depth=0, pkg="", window=1, **flags):
    return {"text": text or "", "desc": desc or "", "hint": hint or "", "id": rid or "", "cls": cls or "", "bounds": tuple(bounds),
            "depth": depth, "pkg": pkg or "", "window": window, "clickable": bool(flags.get("clickable")),
            "enabled": flags.get("enabled", True), "editable": bool(flags.get("editable")), "scrollable": bool(flags.get("scrollable")),
            "checked": flags.get("checked"), "selected": bool(flags.get("selected")), "focused": bool(flags.get("focused")),
            "password": bool(flags.get("password"))}


def flatten(tree):
    """The UI helper's {"windows": [...]} as one node list, top-most window first (so a dialog comes before the
    screen behind it)."""
    out = []
    for w in sorted(tree.get("windows", []), key=lambda w: -int(w.get("layer", 0))):
        for n in w.get("nodes", []):
            out.append(_node(n.get("t"), n.get("s"), n.get("h"), n.get("i"), n.get("c"), n.get("b", (0, 0, 0, 0)), n.get("d", 0),
                             w.get("pkg"), w.get("type", 1), clickable=n.get("k"), enabled=not n.get("off"), editable=n.get("ed"),
                             scrollable=n.get("sc"), checked=None if "ck" not in n else bool(n["ck"]), selected=n.get("sel"),
                             focused=n.get("f"), password=n.get("pw")))
    return out


def parse_xml(xml):
    """A uiautomator dump as the same node list flatten() gives."""
    import xml.etree.ElementTree as ET
    try: root = ET.fromstring(xml)
    except ET.ParseError: return []
    out = []
    def walk(element, depth):
        for node in element.findall("node"):
            m = BOUNDS.fullmatch(node.get("bounds") or "")
            pkg = node.get("package") or ""
            cls = (node.get("class") or "").rsplit(".", 1)[-1]
            yes = lambda attr: node.get(attr) == "true"
            out.append(_node(node.get("text"), node.get("content-desc"), node.get("hint"), node.get("resource-id"), cls,
                             tuple(map(int, m.groups())) if m else (0, 0, 0, 0), depth, pkg,
                             SYSTEM_WINDOW if pkg == "com.android.systemui" else 1,
                             clickable=yes("clickable") or yes("long-clickable"), enabled=node.get("enabled") != "false",
                             editable=cls.endswith("EditText"), scrollable=yes("scrollable"),
                             checked=yes("checked") if yes("checkable") else None, selected=yes("selected"),
                             focused=yes("focused"), password=yes("password")))
            walk(node, depth + 1)
    walk(root, 0)
    return out


def label_of(n): return (n["text"] or n["desc"]).strip()


def tree_links(nodes):
    """(parent, clicker): each node's parent index, and the index of the nearest clickable node at or above it.
    Compose puts the click (and enabled=false) on an unlabelled parent of the Text, so a label's tap kind and
    enabled state come from that clicker."""
    parent, clicker, stack = [None] * len(nodes), [None] * len(nodes), []
    for i, n in enumerate(nodes):
        while stack and (nodes[stack[-1]]["depth"] >= n["depth"] or nodes[stack[-1]]["window"] != n["window"]): stack.pop()
        parent[i] = stack[-1] if stack else None
        clicker[i] = i if n["clickable"] else (clicker[parent[i]] if parent[i] is not None else None)
        stack.append(i)
    return parent, clicker


def usable(nodes, i, clicker):
    c = clicker[i]
    return nodes[i]["enabled"] and (c is None or nodes[c]["enabled"])


def centre(n):
    x1, y1, x2, y2 = n["bounds"]
    return (x1 + x2) // 2, (y1 + y2) // 2


def match_nodes(nodes, text, exact=False):
    """Nodes whose text or content-desc matches, as dicts with label, centre and enabled, plus every label seen.
    A label inside a node that can't be clicked is matched too: the tap at its centre reaches the clickable parent."""
    want = text.strip().lower()
    found, seen = [], []
    _parent, clicker = tree_links(nodes)
    for i, n in enumerate(nodes):
        for label in (n["text"].strip(), n["desc"].strip()):
            if not label: continue
            seen.append(label)
            hit = label.lower() == want if exact else want in label.lower()
            x1, y1, x2, y2 = n["bounds"]
            if hit and x2 > x1 and y2 > y1:
                x, y = centre(n)
                found.append({"label": label, "x": x, "y": y, "enabled": usable(nodes, i, clicker)})
                break
    return found, seen


def find_nodes(xml, text, exact=False): return match_nodes(parse_xml(xml), text, exact)


def _dump(device):
    remote = f"/sdcard/android_dev_tap_{uuid.uuid4().hex}.xml"
    try:
        # uiautomator can crash on exit after writing the file (exit 139), so read it whatever the exit code.
        device_subprocess(device, ["shell", "uiautomator", "dump", remote], 30, max_bytes=4000)
        return device_subprocess(device, ["shell", "cat", remote], 30, max_bytes=400000).stdout
    finally:
        try: device_run(device, ["shell", "rm", "-f", remote], 10, False)
        except Exception: pass


def current_nodes(device, idle_ms=300):
    """(nodes, fast): from the UI helper (~0.1 s) when it works, else from a uiautomator dump (~2 s)."""
    if UI_HELPER:
        import uihelper
        try: return flatten(uihelper.nodes(device, idle_ms)), True
        except Exception as exc: log.warning("UI helper unavailable, using uiautomator dump: %s", exc)
    return parse_xml(_dump(device)), False


def compact(nodes, include_system=False):
    """One line per element an agent can read or act on: 'x,y kind "label" #id [flags]'. x,y is the tap point in
    device pixels. Layout-only nodes are left out, and so are system bars unless include_system."""
    parent, clicker = tree_links(nodes)
    labelled_below = [False] * len(nodes)
    for i in range(len(nodes) - 1, -1, -1):
        if parent[i] is not None and (label_of(nodes[i]) or labelled_below[i]): labelled_below[parent[i]] = True
    lines, hidden, last = [], 0, None
    app = next((n["pkg"] for n in nodes if n["window"] == 1 and n["pkg"]), "")
    keyboard = any(n["window"] == KEYBOARD_WINDOW for n in nodes)
    for i, n in enumerate(nodes):
        x1, y1, x2, y2 = n["bounds"]
        if x2 <= x1 or y2 <= y1 or n["window"] == KEYBOARD_WINDOW: continue
        label = label_of(n)
        wanted = label or n["editable"] or n["checked"] is not None or n["scrollable"] or (n["clickable"] and not labelled_below[i])
        if not wanted: continue
        if n["window"] == SYSTEM_WINDOW and not include_system:
            hidden += 1; continue
        if n["editable"]: kind = "edit"
        elif n["checked"] is not None: kind = "switch" if "Switch" in n["cls"] else "check"
        elif n["clickable"] or (label and clicker[i] is not None): kind = "btn"
        elif n["scrollable"]: kind = "scroll"
        else: kind = "text"
        x, y = centre(n)
        text = label.replace("\n", " / ")
        if len(text) > 100: text = text[:99] + "…"
        parts = [f"{x},{y}", kind]
        if text: parts.append(json.dumps(text, ensure_ascii=False))
        elif n["hint"]: parts.append("hint " + json.dumps(n["hint"][:60], ensure_ascii=False))
        elif not n["id"]: parts.append(n["cls"] or "(no label)")
        if n["text"] and n["desc"] and n["desc"] != n["text"]: parts.append("desc " + json.dumps(n["desc"][:60], ensure_ascii=False))
        if n["id"]: parts.append("#" + n["id"].split(":id/")[-1])
        if kind == "scroll": parts.append(f"area {x1},{y1}-{x2},{y2}")
        flags = [f for f, on in (("off", not usable(nodes, i, clicker)), ("on", n["checked"] is True), ("selected", n["selected"]),
                                 ("focused", n["focused"]), ("password", n["password"])) if on]
        if flags: parts.append("[" + " ".join(flags) + "]")
        line = " ".join(parts)
        if line != last: lines.append(line)
        last = line
    head = f"app: {app or '?'}" + (" | keyboard shown" if keyboard else "") + f" | {len(lines)} elements, x,y = tap point in device px"
    if hidden: head += f" | {hidden} system-bar elements hidden"
    return "\n".join([head, *lines])


def tap_text(device, text, exact=False, index=0, wait_seconds=10, long=False):
    deadline = time.time() + wait_seconds
    seen = []
    while True:
        nodes, fast = current_nodes(device)
        found, seen = match_nodes(nodes, text, exact)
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
        time.sleep(0.3 if fast else 1)


def wait_for_text(device, text, gone=False, exact=False, timeout_seconds=15):
    """Wait until an element matching text is on screen (or, with gone, no longer is)."""
    started = time.time()
    while True:
        nodes, fast = current_nodes(device, idle_ms=0)
        found, seen = match_nodes(nodes, text, exact)
        waited = round(time.time() - started, 1)
        if gone and not found: return {"gone": text, "seconds": waited}
        if found and not gone: return {"found": found[0]["label"], "x": found[0]["x"], "y": found[0]["y"], "seconds": waited}
        if waited >= timeout_seconds:
            return {"error": f"Timed out after {timeout_seconds} s: {text!r} " + ("still shown" if gone else "not shown"),
                    "visible": list(dict.fromkeys(seen))[:60]}
        time.sleep(0.25 if fast else 1)


def emulator_reset(device, timeout=120):
    """Ask a network emulator's host to load its "clean" snapshot. The host watches for
    /data/local/tmp/reset-to-clean and writes "OK <time>" or "FAILED <reason>" to reset-done; the adb link drops
    during the load, so this reconnects while it waits."""
    serial = select(device)
    if not HOST_PORT.fullmatch(serial): raise ValueError("Reset needs a network emulator (host:port), not a USB device")
    started = time.time()
    device_run(serial, ["shell", "rm -f /data/local/tmp/reset-done && touch /data/local/tmp/reset-to-clean"], 20, False)
    while time.time() - started < timeout:
        time.sleep(1)
        try:
            out = run(["-s", serial, "shell", "cat /data/local/tmp/reset-done 2>/dev/null"], 10, False)
            if out.startswith(("OK", "FAILED")): return {"result": out.strip(), "seconds": round(time.time() - started, 1)}
        except Exception: pass
        try: run(["connect", serial], 15, False)
        except Exception: pass
    return {"error": f"No reset answer after {timeout} s: this emulator's host may not run the snapshot reset watcher"}


def apk_package(apk):
    """The package name inside an APK, read with the SDK's aapt2."""
    from config import ANDROID_HOME
    tools = sorted((ANDROID_HOME / "build-tools").glob("*/aapt2"))
    if not tools: return None
    p = subprocess.run([str(tools[-1]), "dump", "packagename", str(apk)], capture_output=True, text=True, timeout=60)
    name = p.stdout.strip().splitlines()[-1] if p.returncode == 0 and p.stdout.strip() else ""
    return name if PKG.fullmatch(name) else None


def install(device, apk, replace=True, grant=False, force=False):
    """adb install, skipped when the device already has this exact APK (same SHA-256 as its installed base.apk).
    Over network adb a reinstall costs 10-30 s and the app's process; an unchanged APK needs neither."""
    import hashlib
    if not force:
        package = apk_package(apk)
        if package:
            paths = [l[8:] for l in device_run(device, ["shell", "pm", "path", package], 20, False).splitlines() if l.startswith("package:")]
            if len(paths) == 1 and re.fullmatch(r"/data/app/[A-Za-z0-9_.~=+-]+(?:/[A-Za-z0-9_.~=+-]+)*/base\.apk", paths[0]):
                on_device = device_run(device, ["shell", "sha256sum", paths[0]], 60, False).split()
                local = hashlib.sha256(apk.read_bytes()).hexdigest()
                if on_device and on_device[0] == local:
                    return f"Skipped: {package} already has this exact APK (sha256 {local[:12]}). Use force=True to reinstall."
    args = ["install", "-t"]
    if replace: args.append("-r")
    if grant: args.append("-g")
    return device_run(device, [*args, str(apk)], 180)


STEP_KINDS = ("tap_text", "tap", "type", "key", "wait_for", "swipe", "sleep", "back")


def run_steps(device, steps):
    """Run UI steps in order, stopping at the first that fails. Each step is a dict with one action key:
    tap_text (+exact, index, wait, long), tap [x, y], type "text", key "NAME", wait_for "text" (+gone, exact, timeout),
    swipe [x1, y1, x2, y2] (+ms), sleep seconds (<= 10), back true."""
    if not isinstance(steps, list) or not 1 <= len(steps) <= 30: raise ValueError("steps must be a list of 1..30 steps")
    done = []
    for number, step in enumerate(steps, 1):
        kinds = [k for k in STEP_KINDS if isinstance(step, dict) and k in step]
        if len(kinds) != 1: raise ValueError(f"Step {number} needs exactly one of {', '.join(STEP_KINDS)}: {step!r}")
        kind, value = kinds[0], step[kinds[0]]
        started = time.time()
        if kind == "tap_text":
            if not isinstance(value, str) or not 0 < len(value.strip()) <= 200: raise ValueError(f"Step {number}: tap_text needs text")
            result = tap_text(device, value, bool(step.get("exact")), int(step.get("index", 0)), min(int(step.get("wait", 10)), 60), bool(step.get("long")))
        elif kind == "wait_for":
            if not isinstance(value, str) or not 0 < len(value.strip()) <= 200: raise ValueError(f"Step {number}: wait_for needs text")
            result = wait_for_text(device, value, bool(step.get("gone")), bool(step.get("exact")), min(int(step.get("timeout", 15)), 120))
        elif kind == "tap":
            x, y = (int(v) for v in value)
            device_run(device, ["shell", "input", "tap", str(x), str(y)]); result = {"tapped": [x, y]}
        elif kind == "swipe":
            x1, y1, x2, y2 = (int(v) for v in value)
            ms = min(max(int(step.get("ms", 300)), 1), 10000)
            device_run(device, ["shell", "input", "swipe", *map(str, (x1, y1, x2, y2, ms))]); result = {"swiped": [x1, y1, x2, y2]}
        elif kind == "type":
            if not isinstance(value, str) or len(value) > 500: raise ValueError(f"Step {number}: type needs text up to 500 characters")
            type_text(device, value); result = {"typed": value}
        elif kind in ("key", "back"):
            key = "BACK" if kind == "back" else str(value)
            if not re.fullmatch(r"[A-Za-z0-9_]+", key): raise ValueError(f"Step {number}: invalid key")
            device_run(device, ["shell", "input", "keyevent", key if key.isdigit() or key.startswith("KEYCODE_") else "KEYCODE_" + key.upper()])
            result = {"key": key}
        else:
            seconds = min(max(float(value), 0), 10); time.sleep(seconds); result = {"slept": seconds}
        entry = {"step": number, kind: value, **result, "seconds": round(time.time() - started, 1)}
        done.append(entry)
        if "error" in result: return {"steps": done, "failed_at": number}
    return {"steps": done, "failed_at": None}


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
