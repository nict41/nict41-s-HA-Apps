"""Instrumented test runs with a short summary. `am instrument -r` prints INSTRUMENTATION_STATUS blocks; this keeps
the counts and each failure's message and top of stack, and saves the full output for anyone who needs it."""
import re
import threading
import time
import uuid

import adb
import uihelper
from config import TEST_RUNS

RUNNER = re.compile(r"^instrumentation:(\S+)/(\S+) \(target=(\S+)\)$")
NAME = re.compile(r"^[A-Za-z0-9_.$]+(?:#[A-Za-z0-9_$]+)?$")
_runs = {}
_lock = threading.Lock()


def instrumentations(device):
    out = adb.device_run(device, ["shell", "pm", "list", "instrumentation"], 30, False)
    return [m.groups() for m in map(RUNNER.match, out.splitlines()) if m]


def pick(device, package):
    found = [r for r in instrumentations(device) if package in (r[0], r[2])]
    if len(found) != 1:
        raise ValueError(f"Expected one test runner for {package}; found {[f'{a}/{b}' for a, b, _ in found] or 'none'}. "
                         "Install the test APK (assembleDebugAndroidTest) and give its package or the app's.")
    return found[0]


def parse(raw):
    results, current, key, failures = {"passed": 0, "failed": 0, "ignored": 0}, {}, None, []
    crash = None
    for line in raw.splitlines():
        if line.startswith("INSTRUMENTATION_STATUS: "):
            key, _, value = line[len("INSTRUMENTATION_STATUS: "):].partition("=")
            current[key] = value
        elif line.startswith("INSTRUMENTATION_STATUS_CODE: "):
            code = line.split(": ", 1)[1].strip()
            name = f"{current.get('class', '?')}#{current.get('test', '?')}"
            if code == "0": results["passed"] += 1
            elif code in ("-2", "-1"):
                results["failed"] += 1
                stack = current.get("stack", "").strip().splitlines()
                failures.append({"test": name, "message": (stack[0] if stack else "")[:500],
                                 "stack": [s.strip() for s in stack[1:9]]})
            elif code in ("-3", "-4"): results["ignored"] += 1
            current, key = {}, None
        elif line.startswith("INSTRUMENTATION_RESULT: shortMsg="):
            crash = line.split("=", 1)[1]
        elif line.startswith(("INSTRUMENTATION_RESULT: ", "INSTRUMENTATION_CODE: ")):
            key = None
        elif key:  # continuation of a multi-line value such as stack
            current[key] += "\n" + line
    results["failures"] = failures[:20]
    if crash: results["crash"] = crash
    if not any(results[k] for k in ("passed", "failed", "ignored")) and not crash:
        results["note"] = "No test results in the output: see the full log"
    return results


def _run(run, device, component, extra, timeout):
    try:
        uihelper.stop(device)  # tests need the UiAutomation connection the helper holds
        p = adb.device_subprocess(device, ["shell", "am", "instrument", "-w", "-r", *extra, component], timeout, max_bytes=4_000_000)
        TEST_RUNS.mkdir(parents=True, exist_ok=True)
        log = TEST_RUNS / f"{run['id']}.txt"
        log.write_text(p.stdout)
        run.update(parse(p.stdout), state="finished", log=str(log))
    except Exception as exc:
        run.update(state="error", error=str(exc)[-2000:])
    run["seconds"] = round(time.time() - run["started"], 1)


def start(device, package, test_class=None, test_package=None, timeout=1800):
    serial = adb.select(device)
    test_pkg, runner, target = pick(serial, package)
    extra = []
    if test_class:
        if not NAME.fullmatch(test_class): raise ValueError("test_class must look like com.x.MyTest or com.x.MyTest#method")
        extra += ["-e", "class", test_class]
    if test_package:
        if not adb.PKG.fullmatch(test_package): raise ValueError("Invalid test_package")
        extra += ["-e", "package", test_package]
    run = {"id": uuid.uuid4().hex[:12], "state": "running", "runner": f"{test_pkg}/{runner}", "target": target,
           "started": time.time()}
    with _lock:
        for old in [k for k, v in _runs.items() if v["state"] != "running"][:-20]: _runs.pop(old)
        _runs[run["id"]] = run
    threading.Thread(target=_run, args=(run, serial, f"{test_pkg}/{runner}", extra, timeout), daemon=True).start()
    return run


def wait(run_id, seconds):
    run = _runs.get(run_id)
    if not run: raise ValueError("Unknown test run id")
    deadline = time.time() + seconds
    while run["state"] == "running" and time.time() < deadline: time.sleep(0.5)
    out = {k: v for k, v in run.items() if k != "started"}
    if run["state"] == "running": out["seconds"] = round(time.time() - run["started"], 1)
    return out
