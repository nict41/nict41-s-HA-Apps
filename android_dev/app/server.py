import asyncio
import contextlib
import functools
import hmac
import json
import logging
import re
import shutil
import uuid

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ImageContent, TextContent
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

import adb
import jobs
import keystore
import setup
import testrun
import uihelper
import process
from config import ANDROID_HOME, GRADLE, HOSTNAME, JOB_TIMEOUT, PIO_CORE, PIO_JOB_TIMEOUT, PIO_ROOTS, PROJECTS, TOKEN, TOKEN_VALID
from paths import pio_project_path, project_file, project_path

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("android_dev")
INSTRUCTIONS = f"""Android builds and control of phones and emulators over network adb (this host has no KVM, so emulators run elsewhere).
Projects are in /share/android_dev/projects/<name>. If your own container mounts /share, edit them there directly.
New project: write settings.gradle.kts and the build files, then call gradle_wrapper, then gradle_run.
Known good: AGP 9.5.0 with its built-in Kotlin, compileSdk 36, Gradle 9.9.0, JDK 21. Use the same Gradle version in every project so builds share one warm daemon.
gradle_run only starts a job. One job runs at a time; while another is running, yours is queued (up to 5 waiting) and starts by itself. Either way call job_wait (returns as soon as it finishes; call again if it is still running), then use list_artifacts.
Each job also writes /share/android_dev/jobs/<job_id>.json when it starts and ends (state, returncode, last 40 log lines): with /share mounted you can wait on that file instead.
Phone: pair once with adb_pair (the pairing port and code), then adb_connect (a different port, which can change).
Then install_apk, launch, logcat, screenshot, ui_dump, adb_pull, adb_push (test files from /share/android_dev/testdata), tap_text (tap by visible text: prefer it to tap), tap, swipe, input_text, key_event. adb_shell runs on the phone.
Reading the screen: ui_dump gives a compact list (one line per element: tap point, kind, label, id, flags; ~1k tokens), usually enough without a picture. screenshot(elements=True) gives the picture and that list in one call.
Use wait_for_text (appears, or gone=True) instead of sleeping. ui_steps runs a whole sequence (tap_text, type, key, wait_for, swipe...) in ONE call and returns the screen: prefer it for multi-step flows. run_tests runs instrumented tests and returns a short pass/fail summary. install_apk skips an APK the device already has. emulator_reset loads a network emulator's clean snapshot (~15 s; shared, so check nobody else is testing). logcat(crashes_only=True) shows just the crash buffer.
Screen reads use a small on-device helper (com.nicholastoo.uihelper, ~0.1 s a read instead of ~2 s); it holds UiAutomation and exits after 2 idle minutes. adb_shell with am instrument/uiautomator and Gradle connected* tasks stop it first; ui_helper_stop frees it by hand.
input_text is ASCII only, and a literal %s types a space. It types 5 letters at a time with short pauses, so the on-screen keyboard keeps up.
Release signing: keystore_create once, then pass signing_keystore to gradle_run and read the ANDROID_SIGNING_* variables in signingConfigs. Keystores cannot be overwritten or exported.
Call status first if anything looks unset. Full guide: DOCS.md in nict41/nict41-s-HA-Apps/android_dev.
ESP32 firmware (PlatformIO 6.2.0): pio_run(path, environment, targets) takes the project's ABSOLUTE path (it must contain platformio.ini) under an allowed root: {', '.join(str(root) for root in PIO_ROOTS)}.
It only starts a job (shared slot and queue with Gradle): call job_wait with a large tail_lines and search the log for "error:" and "warning:", then pio_artifacts(path, environment) for firmware.bin, littlefs.bin, etc.
Builds run with CI=1; the first build downloads ~1 GB of toolchains. No USB here: upload/monitor targets can't work, flash the .bin another way (over Wi-Fi or from a computer)."""
server = MCPServer("android-dev", version="0.3.4", instructions=INSTRUCTIONS)


def tool(description):
    """Register a tool whose failures reach the caller.

    The SDK replaces any exception other than ToolError with a bare
    "Error executing tool <name>", which would hide why adb or a check failed.
    """
    def register(function):
        @functools.wraps(function)
        async def wrapper(*args, **kwargs):
            try:
                return await function(*args, **kwargs)
            except ToolError:
                raise
            except Exception as exc:
                raise ToolError(str(exc) or type(exc).__name__) from exc
        return server.tool(description=description)(wrapper)
    return register


def text_result(value):
    if not isinstance(value, str): value = json.dumps(value, indent=2, default=str)
    return [TextContent(type="text", text=value)]


@tool("Show SDK setup, Java, storage, connected devices, and current build job status.")
async def status() -> list:
    setup_state = dict(setup.state)
    try:
        java = await asyncio.to_thread(process.run, ["java", "-version"], timeout=10, max_bytes=1000)
        java_version = (java.stderr or java.stdout).strip()[:1000]
    except Exception as exc: java_version = str(exc)
    devices = await asyncio.to_thread(adb.devices)
    try: disk = shutil.disk_usage("/data").free
    except OSError: disk = None
    info = {**setup_state, "java_version": java_version, "sdk_path": str(ANDROID_HOME), "disk_free_bytes": disk,
            "adb_devices": devices, "running_job": jobs.CURRENT.get("id") if jobs.CURRENT and jobs.CURRENT.get("state") == "running" else None,
            "queued_jobs": jobs.queue_info()["queued"]}
    return text_result(info)


@tool("Start or rerun verified Android SDK and Gradle setup in the background; poll status for progress. This requires the licence option to be enabled.")
async def sdk_setup() -> list:
    setup.start_setup()
    return text_result(dict(setup.state))


@tool("List Android SDK packages installed in the runtime SDK.")
async def sdk_list() -> list:
    return text_result(await asyncio.to_thread(setup.installed_packages))


@tool("Install Android SDK packages whose names use letters, digits, dot, underscore, semicolon, and dash.")
async def sdk_install(packages: list[str]) -> list:
    if any(not re.fullmatch(r"[A-Za-z0-9._;-]+", item) for item in packages): raise ValueError("Invalid package name")
    if not setup.LICENSE_ACCEPTED: raise ValueError("Enable accept_android_sdk_license before installing SDK packages")
    sdkmanager = ANDROID_HOME / "cmdline-tools/latest/bin/sdkmanager"
    if not sdkmanager.exists(): raise ValueError("SDK is not installed; run sdk_setup first")
    p = await asyncio.to_thread(process.run, [str(sdkmanager), *packages], timeout=600, max_bytes=12000)
    output = p.stdout + p.stderr
    return text_result({"exit_code": p.returncode, "output": output, "truncated": "earlier output truncated" in output})


@tool("List project directories under /share/android_dev/projects.")
async def list_projects() -> list:
    PROJECTS.mkdir(parents=True, exist_ok=True)
    names = sorted(p.name for p in PROJECTS.iterdir() if p.is_dir() and p.resolve().parent == PROJECTS.resolve())
    return text_result({"projects": names[:500], "truncated": len(names) > 500})


@tool("Create Gradle wrapper files using the pinned system Gradle installation.")
async def gradle_wrapper(project: str, gradle_version: str | None = None) -> list:
    path = project_path(project)
    command = [str(GRADLE), "wrapper"]
    if gradle_version:
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,2}", gradle_version): raise ValueError("Invalid Gradle version")
        command += [f"--gradle-version={gradle_version}"]
    p = await asyncio.to_thread(process.run, ["nice", "-n", "10", *command], cwd=path, timeout=300, max_bytes=12000)
    output = p.stdout.splitlines()
    return text_result({"exit_code": p.returncode, "output": "\n".join(output[-100:]), "truncated": len(output) > 100 or any("earlier output truncated" in line for line in output)})


@tool("Run Gradle tasks asynchronously in a project. One job runs at a time; if another is running, this one is queued "
      "(up to 5 waiting) and starts by itself. Then call job_wait.")
async def gradle_run(project: str, tasks: list[str], args: list[str] = [], signing_keystore: str | None = None) -> list:
    path = project_path(project)
    if not (path / "gradlew").is_file(): raise ValueError("Project has no ./gradlew; run gradle_wrapper first")
    if not tasks or any(t.startswith("-") for t in tasks): raise ValueError("Provide one or more Gradle task names")
    env = {}
    if signing_keystore:
        keyfile, metafile = keystore._files(signing_keystore)
        if not keyfile.is_file() or not metafile.is_file(): raise ValueError("Signing keystore not found")
        meta = json.loads(metafile.read_text())
        env = {"ANDROID_SIGNING_STORE_FILE": str(keyfile), "ANDROID_SIGNING_STORE_PASSWORD": meta["store_password"],
               "ANDROID_SIGNING_KEY_ALIAS": meta["alias"], "ANDROID_SIGNING_KEY_PASSWORD": meta["key_password"]}
    if any("ANDROID_SIGNING" in arg for arg in args): raise ValueError("Signing environment variables cannot be set through args")
    if any("connected" in t.lower() for t in tasks): await asyncio.to_thread(uihelper.stop_all)  # tests need UiAutomation
    return text_result(jobs.start_job(project, ["sh", "./gradlew", *tasks, *args], env, JOB_TIMEOUT))


@tool("Run a PlatformIO build asynchronously (shares the one-at-a-time queue with Gradle; then call job_wait).")
async def pio_run(path: str, environment: str | None = None, targets: list[str] = []) -> list:
    project = pio_project_path(path)
    if environment is not None and not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", environment): raise ValueError("Invalid PlatformIO environment")
    if any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", target) for target in targets): raise ValueError("Invalid PlatformIO target")
    command = ["nice", "-n", "10", "pio", "run", "-d", str(project)]
    if environment: command += ["-e", environment]
    for target in targets: command += ["-t", target]
    env = {"PLATFORMIO_CORE_DIR": str(PIO_CORE), "CI": "1", "PLATFORMIO_SETTING_ENABLE_TELEMETRY": "no"}
    return text_result(jobs.start_job(project.name, command, env, PIO_JOB_TIMEOUT, cwd=project))


@tool("Get build job state and a bounded tail of its log.")
async def job_status(job_id: str, tail_lines: int = 100) -> list:
    return text_result(jobs.status(job_id, tail_lines))


@tool("Wait for a build job to finish (or timeout_seconds, at most 290) and return its state and log tail. Some clients give up on a "
      "tool call after about a minute, so the default is 45 s: call again if it is still running. A client that mounts /share can "
      "instead wait for /share/android_dev/jobs/<job_id>.json to show a state other than running.")
async def job_wait(job_id: str, timeout_seconds: int = 45, tail_lines: int = 60) -> list:
    if not 1 <= timeout_seconds <= 290: raise ValueError("timeout_seconds must be 1..290")
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    while True:
        info = jobs.status(job_id, tail_lines)
        if info.get("error") or info.get("state") not in ("queued", "running"): return text_result(info)
        if asyncio.get_running_loop().time() >= deadline:
            info["waited"] = timeout_seconds
            return text_result(info)
        await asyncio.sleep(2)


@tool("Cancel a running build (and its child process group) or remove a queued one from the queue.")
async def job_cancel(job_id: str) -> list:
    return text_result(jobs.cancel(job_id))


@tool("Find APKs, AABs, and test reports under project build output directories.")
async def list_artifacts(project: str) -> list:
    root = project_path(project)
    items = []
    candidates = list(root.glob("**/build/outputs/**/*")) + list(root.glob("**/build/reports/**/*"))
    for p in candidates:
        # One test run writes hundreds of report assets; only the entry pages are artifacts.
        if p.is_file() and (p.suffix in (".apk", ".aab") or p.name == "index.html"):
            stat = p.stat(); items.append({"path": str(p), "size": stat.st_size, "mtime": stat.st_mtime})
    items.sort(key=lambda item: item["mtime"], reverse=True)
    return text_result({"artifacts": items[:500], "truncated": len(items) > 500})


@tool("List PlatformIO firmware artifacts for a build environment, newest first.")
async def pio_artifacts(path: str, environment: str) -> list:
    project = pio_project_path(path)
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", environment): raise ValueError("Invalid PlatformIO environment")
    names = {"firmware.bin", "firmware.elf", "littlefs.bin", "partitions.bin", "bootloader.bin"}
    candidates = [p for p in (project / ".pio" / "build" / environment).glob("*") if p.is_file() and p.name in names]
    candidates += [p for p in (project / "releases").glob("*.bin") if p.is_file()]
    items = [{"path": str(p), "size": p.stat().st_size, "mtime": p.stat().st_mtime} for p in candidates]
    items.sort(key=lambda item: item["mtime"], reverse=True)
    return text_result({"artifacts": items[:500], "truncated": len(items) > 500})


@tool("Pair an Android phone using the wireless debugging pairing host:port and code.")
async def adb_pair(host_port: str, code: str) -> list: return text_result(await asyncio.to_thread(adb.pair, host_port, code))


@tool("Connect adb to a phone's wireless debugging connect host:port.")
async def adb_connect(host_port: str) -> list: return text_result(await asyncio.to_thread(adb.connect, host_port))


@tool("Disconnect adb from a wireless phone host:port.")
async def adb_disconnect(host_port: str) -> list:
    adb.validate_host_port(host_port)
    return text_result(await asyncio.to_thread(adb.run, ["disconnect", host_port]))


@tool("List adb devices.")
async def adb_devices() -> list: return text_result(await asyncio.to_thread(adb.devices))


@tool("Install an APK from the projects root (absolute, or relative to it like hk-go/app/build/outputs/apk/debug/app-debug.apk). "
      "Skipped when the device already has this exact APK; force=True reinstalls anyway.")
async def install_apk(path: str, device: str | None = None, replace: bool = True, grant_permissions: bool = False, force: bool = False) -> list:
    apk = project_file(path)
    return text_result(await asyncio.to_thread(adb.install, device, apk, replace, grant_permissions, force))


def valid_package(value):
    if not adb.PKG.fullmatch(value): raise ValueError("Invalid Android package name")


@tool("Uninstall an Android package from a phone.")
async def uninstall(package: str, device: str | None = None) -> list:
    valid_package(package); return text_result(await asyncio.to_thread(adb.device_run, device, ["uninstall", package]))


@tool("Launch an Android package, optionally specifying its activity.")
async def launch(package: str, activity: str | None = None, device: str | None = None) -> list:
    valid_package(package)
    if activity and not re.fullmatch(r"(?:\.[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*|[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*)", activity):
        raise ValueError("Invalid Android activity name")
    component = package if not activity else f"{package}/{activity}"
    return text_result(await asyncio.to_thread(adb.device_run, device, ["shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"] if not activity else ["shell", "am", "start", "-n", component]))


@tool("Force stop an Android package.")
async def force_stop(package: str, device: str | None = None) -> list:
    valid_package(package); return text_result(await asyncio.to_thread(adb.device_run, device, ["shell", "am", "force-stop", package]))


@tool("Read bounded Android logcat output, optionally filtered to a running package process. "
      "crashes_only=True reads just the crash buffer (Java and native crashes, newest last; package is ignored).")
async def logcat(device: str | None = None, lines: int = 300, package: str | None = None, min_priority: str = "V", crashes_only: bool = False) -> list:
    args = ["logcat", "-d", "-v", "threadtime"]
    if crashes_only:
        out = await asyncio.to_thread(adb.device_run, device, ["logcat", "-d", "-b", "crash", "-v", "threadtime"], 45, False)
        rows = out.splitlines(); count = max(1, min(lines, 5000))
        return text_result({"output": "\n".join(rows[-count:]) or "No crashes in the crash buffer", "truncated": len(rows) > count})
    if package:
        valid_package(package)
        pid = await asyncio.to_thread(adb.device_run, device, ["shell", "pidof", package], 15, False)
        if not pid.strip(): return text_result({"error": f"Package {package} is not running"})
        args += ["--pid", pid.split()[0]]
    if min_priority not in tuple("VDIWEFS"): raise ValueError("Invalid log priority")
    args += ["*:" + min_priority]
    out = await asyncio.to_thread(adb.device_run, device, args, 45, False)
    rows = out.splitlines(); count = max(1, min(lines, 5000))
    return text_result({"output": "\n".join(rows[-count:]), "truncated": len(rows) > count})


@tool("Save a full-resolution phone screenshot and return a preview image resized to at most max_size pixels (320..1600). "
      "elements=True also returns the compact element list (as ui_dump), with exact tap points in device pixels.")
async def screenshot(device: str | None = None, elements: bool = False, max_size: int = 1280) -> list:
    if not 320 <= max_size <= 1600: raise ValueError("max_size must be 320..1600")
    result = await asyncio.to_thread(adb.screenshot, device, max_size)
    size = f" ({result['width']}x{result['height']} device px; multiply preview coordinates by {result['scale']} for tap)" if result.get("scale") else ""
    content = [TextContent(type="text", text=f"Screenshot: {result['path']}{size}"), ImageContent(type="image", data=result["data"], mime_type="image/png")]
    if elements:
        nodes, _fast = await asyncio.to_thread(adb.current_nodes, device, 0)
        content.append(TextContent(type="text", text=adb.compact(nodes)))
    return content


@tool("Copy a file off the device into /share/android_dev/pulls and return its path. Give package to read a debuggable app's private file (a relative path is inside its data directory, e.g. files/debug.log). Up to 200 MB.")
async def adb_pull(remote_path: str, package: str | None = None, device: str | None = None) -> list:
    return text_result(await asyncio.to_thread(adb.pull, remote_path, device, package))


@tool("Copy a file from /share/android_dev/testdata (a name relative to it, or an absolute path inside it) onto the device, "
      "to a file under /data/local/tmp/ or /sdcard/. For test inputs such as GPS replay scripts. Up to 50 MB.")
async def adb_push(local_path: str, remote_path: str, device: str | None = None) -> list:
    return text_result(await asyncio.to_thread(adb.push, local_path, remote_path, device))


@tool("List what is on the phone's screen: one line per element an agent can read or act on, "
      "'x,y kind \"label\" #id [flags]' where x,y is the tap point in device pixels (kind: btn, edit, check, switch, scroll, text). "
      "Layout-only nodes and system bars are left out (include_system=True keeps the bars). raw=True returns uiautomator XML instead.")
async def ui_dump(device: str | None = None, raw: bool = False, include_system: bool = False) -> list:
    if not raw:
        nodes, fast = await asyncio.to_thread(adb.current_nodes, device)
        return [TextContent(type="text", text=adb.compact(nodes, include_system))]
    await asyncio.to_thread(uihelper.stop, device)  # uiautomator needs the UiAutomation connection the helper holds
    def capture():
        remote = f"/sdcard/android_dev_{uuid.uuid4().hex}.xml"
        try:
            dumped = adb.device_run(device, ["shell", "uiautomator", "dump", remote], 30, False)
            if "error" in dumped.lower(): return {"xml": dumped[-4000:], "truncated": False, "exit_code": 1}
            result = adb.device_subprocess(device, ["shell", "cat", remote], 30, max_bytes=50000)
            return {"xml": result.stdout[-50000:], "truncated": "earlier output truncated" in result.stdout, "exit_code": result.returncode}
        finally:
            try: adb.device_run(device, ["shell", "rm", "-f", remote], 10, False)
            except Exception: pass
    return text_result(await asyncio.to_thread(capture))


@tool("Tap the on-screen element whose text or content description matches (case-insensitive; exact=False matches a part). "
      "Waits up to wait_seconds for it to appear and be enabled, then taps its centre; index picks among several matches. "
      "long=True long-presses. Returns what it tapped, or the visible texts if nothing matched.")
async def tap_text(text: str, exact: bool = False, index: int = 0, wait_seconds: int = 10, long: bool = False, device: str | None = None) -> list:
    if not text.strip() or len(text) > 200: raise ValueError("text must be 1..200 characters")
    if not 0 <= wait_seconds <= 60: raise ValueError("wait_seconds must be 0..60")
    if not 0 <= index <= 50: raise ValueError("index must be 0..50")
    return text_result(await asyncio.to_thread(adb.tap_text, device, text, exact, index, wait_seconds, long))


@tool("Wait until an element whose text or content description matches is on screen (gone=True: until none is), "
      "checking several times a second. Returns its tap point and how long it took, or the visible texts on timeout.")
async def wait_for_text(text: str, gone: bool = False, exact: bool = False, timeout_seconds: int = 15, device: str | None = None) -> list:
    if not text.strip() or len(text) > 200: raise ValueError("text must be 1..200 characters")
    if not 1 <= timeout_seconds <= 120: raise ValueError("timeout_seconds must be 1..120")
    return text_result(await asyncio.to_thread(adb.wait_for_text, device, text, gone, exact, timeout_seconds))


@tool("Reset a network emulator to its saved clean snapshot (~15 s; the emulator's host must run the reset watcher, "
      "as 192.168.8.37:5555 does). App versions and data roll back to when the snapshot was saved, so reinstall newer APKs after. "
      "The reset is shared: check no other session is testing on the emulator first.")
async def emulator_reset(device: str | None = None) -> list:
    await asyncio.to_thread(uihelper.forget, device)
    return text_result(await asyncio.to_thread(adb.emulator_reset, device))


@tool("Run several UI steps in one call, in order, stopping at the first that fails, then return the compact screen. "
      "Each step is an object with ONE action: {\"tap_text\": \"Find journeys\"} (+exact, index, wait s, long), {\"tap\": [x, y]}, "
      "{\"type\": \"text\"} (ASCII, into the focused field), {\"key\": \"ENTER\"}, {\"back\": true}, "
      "{\"wait_for\": \"Option 1\"} (+gone, exact, timeout s), {\"swipe\": [x1, y1, x2, y2]} (+ms), {\"sleep\": 1.5} (max 10). Up to 30 steps.")
async def ui_steps(steps: list[dict], device: str | None = None, final_screen: bool = True) -> list:
    result = await asyncio.to_thread(adb.run_steps, device, steps)
    content = [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]
    if final_screen:
        nodes, _fast = await asyncio.to_thread(adb.current_nodes, device, 300)
        content.append(TextContent(type="text", text=adb.compact(nodes)))
    return content


@tool("Run instrumented tests on the device (the test APK must be installed: assembleDebugAndroidTest, then install_apk) and "
      "return a short summary: passed, failed, ignored, and each failure's message and top of stack; the full output is saved "
      "under /share/android_dev/testruns. package is the app's or the test APK's package. test_class narrows it "
      "(com.x.MyTest or com.x.MyTest#method). Waits up to wait_seconds (max 50), then returns the run id if still running: "
      "call test_result. Stops the UI helper first, since tests need UiAutomation.")
async def run_tests(package: str, test_class: str | None = None, test_package: str | None = None, wait_seconds: int = 45,
                    timeout_minutes: int = 30, device: str | None = None) -> list:
    valid_package(package)
    if not 1 <= timeout_minutes <= 120: raise ValueError("timeout_minutes must be 1..120")
    run = await asyncio.to_thread(testrun.start, device, package, test_class, test_package, timeout_minutes * 60)
    return text_result(await asyncio.to_thread(testrun.wait, run["id"], max(0, min(wait_seconds, 50))))


@tool("Wait (up to wait_seconds, max 50) for a run_tests run and return its summary, or its state if still running.")
async def test_result(run_id: str, wait_seconds: int = 45) -> list:
    return text_result(await asyncio.to_thread(testrun.wait, run_id, max(0, min(wait_seconds, 50))))


@tool("Stop the on-device UI helper so an instrumented test (or uiautomator) can use UiAutomation. "
      "The next screen read starts it again.")
async def ui_helper_stop(device: str | None = None) -> list:
    return text_result({"stopped": await asyncio.to_thread(uihelper.stop, device)})


@tool("Tap screen coordinates (device pixels: screenshot previews are scaled, see the scale in the screenshot result).")
async def tap(x: int, y: int, device: str | None = None) -> list:
    return text_result(await asyncio.to_thread(adb.device_run, device, ["shell", "input", "tap", str(x), str(y)]))


@tool("Swipe between screen coordinates.")
async def swipe(x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300, device: str | None = None) -> list:
    if not 1 <= duration_ms <= 60000: raise ValueError("duration_ms must be 1..60000")
    return text_result(await asyncio.to_thread(adb.device_run, device, ["shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration_ms)]))


@tool("Type text into the focused Android field.")
async def input_text(text: str, device: str | None = None) -> list:
    return text_result(await asyncio.to_thread(adb.type_text, device, text))


@tool("Send an Android key event by key code or documented key name.")
async def key_event(key: str, device: str | None = None) -> list:
    if not re.fullmatch(r"[A-Za-z0-9_]+", key): raise ValueError("Invalid key event")
    return text_result(await asyncio.to_thread(adb.device_run, device, ["shell", "input", "keyevent", key]))


@tool("Run an explicitly requested command in the phone's shell.")
async def adb_shell(command: str, device: str | None = None, timeout_seconds: int = 30) -> list:
    if not 1 <= timeout_seconds <= 300: raise ValueError("timeout_seconds must be 1..300")
    if "am instrument" in command or "uiautomator" in command: await asyncio.to_thread(uihelper.stop, device)
    p = await asyncio.to_thread(adb.device_subprocess, device, ["shell", command], timeout_seconds, max_bytes=12000)
    output = p.stdout.splitlines()
    return text_result({"exit_code": p.returncode, "output": "\n".join(output[-200:]), "truncated": len(output) > 200 or any("earlier output truncated" in line for line in output)})


@tool("Create a release signing keystore. Passwords are generated privately and never returned.")
async def keystore_create(name: str, alias: str = "release", dname: str | None = None) -> list:
    return text_result(await asyncio.to_thread(keystore.create, name, alias, dname))


@tool("List signing keystore names and SHA-256 fingerprints.")
async def keystore_list() -> list:
    items = await asyncio.to_thread(keystore.listing)
    return text_result({"keystores": items[:100], "truncated": len(items) > 100})


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path != "/health":
            if not TOKEN_VALID:
                log.error("MCP request refused: configure mcp_token with at least 32 characters")
                return JSONResponse({"error": "MCP unavailable: configure mcp_token with at least 32 characters"}, status_code=503)
            supplied = request.headers.get("authorization", "")
            candidate = supplied[7:] if supplied.startswith("Bearer ") else ""
            if not hmac.compare_digest(candidate.encode(), TOKEN.encode()):
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
        return await call_next(request)


async def health(_request): return JSONResponse({"status": "ok"})


app = server.streamable_http_app(
    streamable_http_path="/mcp", json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
        allowed_hosts=[f"{HOSTNAME}:8200", f"{HOSTNAME}:*", "localhost:*"]),
    host="0.0.0.0")
app.add_middleware(AuthMiddleware)
app.router.routes.append(Route("/health", health, methods=["GET"]))
_mcp_lifespan = app.router.lifespan_context


@contextlib.asynccontextmanager
async def lifespan(application):
    jobs.gradle_properties()
    setup.start_setup()
    async with _mcp_lifespan(application) as state:
        yield state


app.router.lifespan_context = lifespan


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8200)
