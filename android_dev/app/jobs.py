import json
import os
import re
import selectors
import signal
import subprocess
import threading
import time
import uuid

from config import DAEMON_IDLE_MINUTES, DATA, GRADLE_HOME, HEAP_GB, JOB_STATES, JOB_TIMEOUT, WORKERS
from paths import project_path

JOBS = DATA / "jobs"
JOBS.mkdir(parents=True, exist_ok=True)
LOCK = threading.Lock()
CURRENT = None
RECORDS = {}
# Jobs waiting for the single build slot, oldest first. Held in memory only: an app restart drops them.
QUEUE = []
MAX_QUEUE = 5
PRIVATE_KEYS = ("process", "launch")
REDACT_KEYS = ("ANDROID_SIGNING_STORE_PASSWORD", "ANDROID_SIGNING_KEY_PASSWORD")


def gradle_properties():
    GRADLE_HOME.mkdir(parents=True, exist_ok=True)
    (GRADLE_HOME / "gradle.properties").write_text(
        f"org.gradle.jvmargs=-Xmx{HEAP_GB}g -XX:+UseParallelGC -Dfile.encoding=UTF-8\n"
        f"org.gradle.workers.max={WORKERS}\norg.gradle.parallel=true\norg.gradle.caching=true\n"
        f"org.gradle.daemon.idletimeout={DAEMON_IDLE_MINUTES * 60_000}\n", encoding="utf-8")


def _redact(data: bytes, env: dict) -> bytes:
    for key in REDACT_KEYS:
        val = env.get(key)
        if val:
            data = data.replace(val.encode(), b"[REDACTED]")
    return data


def publish_state(record, tail=None):
    """Write /share/android_dev/jobs/<id>.json (state, return code, times, and on finish the log's last 40 lines,
    already redacted). Keeps the newest 50. Never raises: the build matters more than the note."""
    try:
        JOB_STATES.mkdir(parents=True, exist_ok=True)
        info = {k: record.get(k) for k in ("id", "state", "project", "returncode", "queued_at", "started", "finished", "error") if record.get(k) is not None}
        if tail is not None: info["log_tail"] = tail
        tmp = JOB_STATES / f".{record['id']}.tmp"
        tmp.write_text(json.dumps(info), encoding="utf-8")
        tmp.replace(JOB_STATES / f"{record['id']}.json")
        for old in sorted(JOB_STATES.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[50:]: old.unlink(missing_ok=True)
    except Exception:
        pass


def _drain(stream) -> bytes:
    # Never read to EOF here: a daemon left behind by the build can hold the pipe open.
    os.set_blocking(stream.fileno(), False)
    data = bytearray()
    while True:
        try: chunk = os.read(stream.fileno(), 65536)
        except BlockingIOError: return bytes(data)
        if not chunk: return bytes(data)
        data.extend(chunk)


def _run_job(job_id, command, cwd, env, timeout, record):
    global CURRENT
    log_path = JOBS / f"{job_id}.log"
    started = time.time()
    record["started"] = started
    try:
        with log_path.open("wb") as out:
            argv = command if command[:1] == ["nice"] else ["nice", "-n", "10", *command]
            proc = subprocess.Popen(argv, cwd=cwd, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            record.update(process=proc, pid=proc.pid, state="running")
            publish_state(record)
            written = 0
            pending = b""
            secrets = [env[key].encode() for key in REDACT_KEYS if env.get(key)]
            overlap = max((len(secret) for secret in secrets), default=0)

            def emit(chunk, final=False):
                nonlocal pending, written
                pending += chunk
                amount = len(pending) if final else max(0, len(pending) - overlap)
                # Keep any secret prefix that would otherwise straddle the write boundary.
                if not final:
                    changed = True
                    while changed and amount:
                        changed = False
                        for secret in secrets:
                            for size in range(min(len(secret) - 1, amount), 0, -1):
                                if pending[amount - size:amount] == secret[:size]:
                                    amount -= size
                                    changed = True
                                    break
                            if changed: break
                safe = _redact(pending[:amount], env)
                pending = pending[amount:]
                if not safe: return
                remaining = 10 * 1024 * 1024 - written
                if remaining > 0:
                    if len(safe) > remaining: record["log_truncated"] = True
                    safe = safe[:remaining]
                    out.write(safe); written += len(safe); out.flush()
                elif safe: record["log_truncated"] = True

            selector = selectors.DefaultSelector()
            selector.register(proc.stdout, selectors.EVENT_READ)
            with LOCK:
                (JOBS / "state.json").write_text(json.dumps({"running": job_id}))
            try:
                while True:
                    ready = selector.select(timeout=0.1)
                    try: chunk = os.read(proc.stdout.fileno(), 65536) if ready else b""
                    except OSError: chunk = b""
                    if chunk:
                        emit(chunk)
                    elif ready:
                        time.sleep(0.1)  # stdout closed before the process exited
                    if proc.poll() is not None:
                        emit(_drain(proc.stdout), final=True)
                        break
                    if record.get("cancelled"):
                        record["state"] = "cancelled"
                        break
                    if time.time() - started >= timeout:
                        record["state"] = "timed_out"
                        break
                if record.get("state") in ("cancelled", "timed_out"):
                    try: os.killpg(proc.pid, signal.SIGTERM)
                    except ProcessLookupError: pass
                    try: proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        try: os.killpg(proc.pid, signal.SIGKILL)
                        except ProcessLookupError: pass
                        proc.wait()
                    emit(_drain(proc.stdout), final=True)
                else:
                    record.update(state="succeeded" if proc.returncode == 0 else "failed", returncode=proc.returncode)
            finally:
                selector.close()
                if proc.stdout: proc.stdout.close()
    except Exception as exc:
        record.update(state="failed", error=str(exc))
        with log_path.open("ab") as out: out.write((str(exc) + "\n").encode())
    finally:
        record["finished"] = time.time()
        record["process"] = None
        try: tail = log_path.read_bytes().decode(errors="replace").splitlines()[-40:]
        except OSError: tail = []
        publish_state(record, tail)
        with LOCK:
            logs = sorted(JOBS.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in logs[20:]: old.unlink(missing_ok=True)
            # Only the job holding the slot frees it and starts the next one.
            if CURRENT is record:
                CURRENT = None
                (JOBS / "state.json").write_text(json.dumps({"running": None}))
                _start_next_locked()


def _launch_locked(record):
    """Start a queued record. Caller holds LOCK and has checked the slot is free."""
    global CURRENT
    CURRENT = record
    command, cwd, env, timeout = record.pop("launch")
    thread = threading.Thread(target=_run_job, args=(record["id"], command, cwd, env, timeout, record), daemon=True)
    thread.start()


def _start_next_locked():
    while QUEUE:
        record = QUEUE.pop(0)
        if record.get("cancelled"): continue
        _launch_locked(record)
        return


def start_job(project, command, env=None, timeout=None, cwd=None):
    """Run the job now if the slot is free, otherwise queue it (up to MAX_QUEUE waiting)."""
    path = project_path(project) if cwd is None else cwd
    gradle_properties()
    merged = os.environ.copy()
    if env: merged.update(env)
    with LOCK:
        busy = CURRENT is not None and CURRENT.get("state") in ("queued", "running")
        waiting = [r for r in QUEUE if not r.get("cancelled")]
        if busy and len(waiting) >= MAX_QUEUE:
            return {"error": f"Build queue is full ({MAX_QUEUE} waiting behind job {CURRENT['id']}); try again later"}
        job_id = uuid.uuid4().hex[:12]
        record = {"id": job_id, "state": "queued", "project": project, "queued_at": time.time(), "process": None,
                  "launch": (command, path, merged, timeout or JOB_TIMEOUT)}
        RECORDS[job_id] = record
        if not busy:
            _launch_locked(record)
            return {"job_id": job_id, "state": "queued"}
        QUEUE.append(record)
        publish_state(record)
        return {"job_id": job_id, "state": "queued", "position": len(waiting) + 1, "running": CURRENT["id"],
                "note": "Another job is running; this one starts automatically when the jobs ahead finish. Use job_wait as usual."}


def queue_info():
    with LOCK:
        return {"running": CURRENT["id"] if CURRENT and CURRENT.get("state") in ("queued", "running") else None,
                "queued": [{"id": r["id"], "project": r.get("project")} for r in QUEUE if not r.get("cancelled")]}


def status(job_id, tail_lines=100):
    if not re.fullmatch(r"[0-9a-f]{12}", job_id): return {"error": "Invalid job id"}
    record = RECORDS.get(job_id)
    path = JOBS / f"{job_id}.log"
    if not record and not path.exists(): return {"error": "Unknown job id"}
    data = path.read_bytes() if path.exists() else b""
    lines = data.decode(errors="replace").splitlines()
    tail_lines = max(1, min(int(tail_lines), 1000))
    info = {k: v for k, v in (record or {}).items() if k not in PRIVATE_KEYS}
    if record and record in QUEUE:
        info["position"] = [r for r in QUEUE if not r.get("cancelled")].index(record) + 1
    if not info:
        info = {"id": job_id, "state": "lost" if json.loads((JOBS / "state.json").read_text()).get("running") == job_id else "finished_unknown"}
    info["log"] = "\n".join(lines[-tail_lines:])
    info["truncated"] = len(lines) > tail_lines
    return info


def cancel(job_id):
    if not re.fullmatch(r"[0-9a-f]{12}", job_id): return {"error": "Invalid job id"}
    with LOCK:
        for record in QUEUE:
            if record["id"] == job_id and not record.get("cancelled"):
                QUEUE.remove(record)
                record.pop("launch", None)
                record.update(cancelled=True, state="cancelled", finished=time.time())
                publish_state(record, [])
                return {"job_id": job_id, "state": "cancelled"}
    if not CURRENT or CURRENT.get("id") != job_id or CURRENT.get("state") not in ("queued", "running"):
        return {"error": "No running or queued job with that id"}
    CURRENT["cancelled"] = True
    return {"job_id": job_id, "state": "cancelling"}
