import asyncio
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import adb
import jobs
import keystore
import paths
import setup
import server

TOKEN = "test-token-that-is-at-least-32-characters"
HOST = "beb500c8-android-dev:8200"


def test_http_auth_health_and_mcp_protocol(monkeypatch):
    monkeypatch.setattr(server, "TOKEN_VALID", True)
    monkeypatch.setattr(server, "TOKEN", TOKEN)
    with TestClient(server.app, base_url="http://" + HOST) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.post("/mcp", json={}).status_code == 401
        assert client.post("/mcp", headers={"Authorization": "Bearer wrong"}, json={}).status_code == 401
        headers = {"Authorization": f"Bearer {TOKEN}"}
        initialized = client.post("/mcp", headers=headers, json={"jsonrpc":"2.0", "id":1,
            "method":"initialize", "params":{"protocolVersion":"2025-06-18", "capabilities":{},
            "clientInfo":{"name":"pytest","version":"1"}}})
        assert initialized.status_code == 200, initialized.text
        session = initialized.headers["mcp-session-id"]
        headers["Mcp-Session-Id"] = session
        listing = client.post("/mcp", headers=headers, json={"jsonrpc":"2.0", "id":2, "method":"tools/list", "params":{}})
        assert listing.status_code == 200 and "sdk_setup" in listing.text
        called = client.post("/mcp", headers=headers, json={"jsonrpc":"2.0", "id":3, "method":"tools/call",
            "params":{"name":"list_projects", "arguments":{}}})
        assert called.status_code == 200
        result = called.json()["result"]
        assert not result.get("isError") and json.loads(result["content"][0]["text"])["projects"] == []
        monkeypatch.setattr(server.adb, "screenshot", lambda device, max_size=1280: {"path": "/x.png", "data": "aGk="})
        shot = client.post("/mcp", headers=headers, json={"jsonrpc":"2.0", "id":4, "method":"tools/call",
            "params":{"name":"screenshot", "arguments":{}}}).json()["result"]["content"]
        assert [item["type"] for item in shot] == ["text", "image"] and shot[1]["data"] == "aGk="
        failed = client.post("/mcp", headers=headers, json={"jsonrpc":"2.0", "id":5, "method":"tools/call",
            "params":{"name":"gradle_run", "arguments":{"project":"../x", "tasks":["a"]}}}).json()["result"]
        assert failed["isError"] and "Invalid project name" in failed["content"][0]["text"]
        foreign = client.post("/mcp", headers={"Authorization": f"Bearer {TOKEN}", "Host": "attacker.invalid:8200"}, json={})
        assert foreign.status_code == 421


def test_invalid_config_token_returns_503(monkeypatch):
    monkeypatch.setattr(server, "TOKEN_VALID", False)
    client = TestClient(server.app, base_url="http://" + HOST)
    assert client.post("/mcp", json={}).status_code == 503
    client.close()


def test_hostname_security_allows_supervisor_and_rejects_other_host():
    from mcp.server.transport_security import TransportSecuritySettings, TransportSecurityMiddleware
    settings = TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=["beb500c8-android-dev:8200"])
    middleware = TransportSecurityMiddleware(settings)
    assert middleware._validate_host(HOST)
    assert not middleware._validate_host("attacker.invalid:8200")


def test_token_guards_every_path_and_survives_non_ascii(monkeypatch):
    monkeypatch.setattr(server, "TOKEN_VALID", True)
    monkeypatch.setattr(server, "TOKEN", TOKEN)
    client = TestClient(server.app, base_url="http://" + HOST)
    assert client.get("/anything-else").status_code == 401
    assert client.post("/mcp", headers={"Authorization": "Bearer caf\u00e9".encode("latin-1")}, json={}).status_code == 401
    client.close()


def test_token_is_not_inherited_by_builds():
    assert "MCP_TOKEN" not in os.environ


def test_setup_rerun_with_tools_present_needs_no_network(tmp_path, monkeypatch):
    sdk = tmp_path / "sdk"; (sdk / "platform-tools").mkdir(parents=True); (sdk / "platform-tools" / "adb").touch()
    gradle = tmp_path / "gradle"; gradle.touch()
    monkeypatch.setattr(setup, "ANDROID_HOME", sdk)
    monkeypatch.setattr(setup, "GRADLE", gradle)
    monkeypatch.setattr(setup, "LICENSE_ACCEPTED", True)
    monkeypatch.setattr(setup, "fetch", lambda *a, **k: pytest.fail("download called"))
    assert setup.sdk_setup()["setup"] == "ready"


def test_install_zip_keeps_executable_bit(tmp_path, monkeypatch):
    archive = tmp_path / "good.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        info = zipfile.ZipInfo("gradle-9.8.2/bin/gradle"); info.external_attr = 0o100755 << 16
        zf.writestr(info, "#!/bin/sh\n")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    monkeypatch.setattr(setup.urllib.request, "urlopen", lambda *a, **k: archive.open("rb"))
    target = tmp_path / "tools" / "gradle"
    setup._install_zip("https://example.invalid", target, digest=digest, strip_dir="gradle-9.8.2")
    assert os.access(target / "bin" / "gradle", os.X_OK)


DAEMON = "import os,subprocess,sys; subprocess.Popen(['sleep','5']); print('done', flush=True)"


def test_process_run_returns_when_a_daemon_holds_the_pipe():
    import process
    started = time.monotonic()
    result = process.run([sys.executable, "-c", DAEMON], timeout=4)
    assert result.returncode == 0 and "done" in result.stdout and time.monotonic() - started < 3


def test_job_finishes_when_a_daemon_holds_the_pipe(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "JOBS", tmp_path)
    project = tmp_path / "p"; project.mkdir()
    monkeypatch.setattr(jobs, "project_path", lambda _name: project)
    monkeypatch.setattr(jobs, "gradle_properties", lambda: None)
    jobs.CURRENT = None
    job = jobs.start_job("p", [sys.executable, "-c", DAEMON], timeout=4)
    for _ in range(40):
        if jobs.status(job["job_id"])["state"] == "succeeded": break
        time.sleep(.05)
    info = jobs.status(job["job_id"])
    assert info["state"] == "succeeded" and "done" in info["log"]


def test_license_gate_never_downloads(monkeypatch):
    monkeypatch.setattr(setup, "LICENSE_ACCEPTED", False)
    monkeypatch.setattr(setup, "fetch", lambda *a, **k: pytest.fail("download called"))
    assert setup.sdk_setup()["setup"] == "waiting_for_license"


def test_checksum_mismatch_keeps_install_absent(tmp_path, monkeypatch):
    target = tmp_path / "install"
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zf: zf.writestr("cmdline-tools/bin/sdkmanager", "bad")
    monkeypatch.setattr(setup.urllib.request, "urlopen", lambda *a, **k: archive.open("rb"))
    with pytest.raises(ValueError): setup._install_zip("https://example.invalid", target, digest="wrong")
    assert not target.exists()


def test_project_traversal_and_symlink_escape(tmp_path, monkeypatch):
    root = tmp_path / "projects"; root.mkdir()
    monkeypatch.setattr(paths, "PROJECTS", root)
    with pytest.raises(ValueError): paths.project_path("../escape")
    outside = tmp_path / "outside"; outside.mkdir()
    (root / "link").symlink_to(outside)
    with pytest.raises(ValueError): paths.project_path("link")
    outside_apk = outside / "app.apk"; outside_apk.write_bytes(b"fake apk")
    with pytest.raises(ValueError): paths.project_file(str(outside_apk))
    (root / "escaped.apk").symlink_to(outside_apk)
    with pytest.raises(ValueError): paths.project_file(str(root / "escaped.apk"))


def test_pio_project_path_checks_roots_symlinks_and_platformio_ini(tmp_path, monkeypatch):
    root = tmp_path / "esp"; root.mkdir()
    (root / "platformio.ini").write_text("[env:ipstube]\n")
    project = root / "tube"; project.mkdir(); (project / "platformio.ini").write_text("[env:ipstube]\n")
    outside = tmp_path / "outside"; outside.mkdir(); (outside / "platformio.ini").write_text("")
    empty = root / "empty"; empty.mkdir()
    monkeypatch.setattr(paths, "PIO_ROOTS", [root])
    assert paths.pio_project_path(str(project)) == project.resolve()
    assert paths.pio_project_path(str(root)) == root.resolve()
    with pytest.raises(ValueError): paths.pio_project_path(str(outside))
    with pytest.raises(ValueError): paths.pio_project_path(str(root / ".." / "outside"))
    (root / "link").symlink_to(outside)
    with pytest.raises(ValueError): paths.pio_project_path(str(root / "link"))
    with pytest.raises(ValueError): paths.pio_project_path(str(empty))
    with pytest.raises(ValueError): paths.pio_project_path(str(root / "missing"))


def test_pio_run_validates_names_and_builds_command(tmp_path, monkeypatch):
    root = tmp_path / "esp"; project = root / "tube"; project.mkdir(parents=True)
    (project / "platformio.ini").write_text("[env:ipstube]\n")
    monkeypatch.setattr(paths, "PIO_ROOTS", [root])
    captured = {}
    def fake_start(project_name, command, env=None, timeout=None, cwd=None):
        captured.update(project=project_name, command=command, env=env, timeout=timeout, cwd=cwd)
        return {"job_id": "abc123def456", "state": "queued"}
    monkeypatch.setattr(jobs, "start_job", fake_start)
    for environment, targets in (("bad env", []), ("ipstube", ["bad target"]), ("ipstube", ["../bad"])):
        with pytest.raises(server.ToolError, match="Invalid PlatformIO"):
            asyncio.run(server.pio_run(str(project), environment, targets))
    assert not captured
    result = json.loads(asyncio.run(server.pio_run(str(project), "ipstube", ["buildfs", "upload"]))[0].text)
    assert result == {"job_id": "abc123def456", "state": "queued"}
    assert captured["command"] == ["nice", "-n", "10", "pio", "run", "-d", str(project.resolve()),
                                   "-e", "ipstube", "-t", "buildfs", "-t", "upload"]
    assert captured["env"] == {"PLATFORMIO_CORE_DIR": str(server.PIO_CORE), "CI": "1",
                               "PLATFORMIO_SETTING_ENABLE_TELEMETRY": "no"}
    assert captured["timeout"] == server.PIO_JOB_TIMEOUT
    assert captured["cwd"] == project.resolve()


def test_pio_artifacts_lists_build_and_release_files_newest_first(tmp_path, monkeypatch):
    root = tmp_path / "esp"; project = root / "tube"
    build = project / ".pio" / "build" / "ipstube"; build.mkdir(parents=True)
    releases = project / "releases"; releases.mkdir()
    (project / "platformio.ini").write_text("[env:ipstube]\n")
    for name in ("firmware.bin", "firmware.elf", "littlefs.bin", "partitions.bin", "bootloader.bin", "notes.txt"):
        (build / name).write_bytes(name.encode())
    (releases / "tube-1.bin").write_bytes(b"release")
    (releases / "ignore.elf").write_bytes(b"ignore")
    candidates = [path for path in build.iterdir() if path.is_file()] + [path for path in releases.iterdir() if path.is_file()]
    for path in candidates: os.utime(path, (1000, 1000))
    for index, path in enumerate((build / "firmware.bin", build / "firmware.elf", releases / "tube-1.bin")):
        os.utime(path, (1001 + index, 1001 + index))
    monkeypatch.setattr(paths, "PIO_ROOTS", [root])
    listed = json.loads(asyncio.run(server.pio_artifacts(str(project), "ipstube"))[0].text)["artifacts"]
    assert [Path(item["path"]).name for item in listed][:2] == ["tube-1.bin", "firmware.elf"]
    assert {Path(item["path"]).name for item in listed} == {
        "firmware.bin", "firmware.elf", "littlefs.bin", "partitions.bin", "bootloader.bin", "tube-1.bin"}
    with pytest.raises(server.ToolError, match="Invalid PlatformIO environment"):
        asyncio.run(server.pio_artifacts(str(project), "../ipstube"))


def test_start_job_with_cwd_is_still_single_flight(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DATA", tmp_path)
    monkeypatch.setattr(jobs, "JOBS", tmp_path / "jobs"); jobs.JOBS.mkdir()
    cwd = tmp_path / "esp"; cwd.mkdir()
    monkeypatch.setattr(jobs, "project_path", lambda _name: pytest.fail("project_path called with cwd"))
    monkeypatch.setattr(jobs, "gradle_properties", lambda: None)
    jobs.CURRENT = None
    first = jobs.start_job("esp", [sys.executable, "-c", "import time; time.sleep(10)"], timeout=5, cwd=cwd)
    assert first["job_id"]
    second = jobs.start_job("esp", ["/bin/true"], cwd=cwd)
    assert second["position"] == 1 and second["running"] == first["job_id"]
    assert jobs.cancel(second["job_id"])["state"] == "cancelled"
    jobs.cancel(first["job_id"])
    for _ in range(60):
        if jobs.status(first["job_id"])["state"] == "cancelled": break
        time.sleep(.05)
    assert jobs.status(first["job_id"])["state"] == "cancelled"


def test_job_single_flight_cancel_timeout_and_redaction(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DATA", tmp_path)
    monkeypatch.setattr(jobs, "JOBS", tmp_path / "jobs"); jobs.JOBS.mkdir()
    project = tmp_path / "p"; project.mkdir()
    monkeypatch.setattr(jobs, "project_path", lambda _name: project)
    jobs.CURRENT = None
    monkeypatch.setattr(jobs, "gradle_properties", lambda: None)
    first = jobs.start_job("p", [sys.executable, "-c", "import time; time.sleep(10)"], timeout=5)
    assert first["job_id"]
    queued = jobs.start_job("p", ["/bin/true"])
    assert queued["state"] == "queued" and queued["position"] == 1
    assert jobs.cancel(queued["job_id"])["state"] == "cancelled"
    time.sleep(.15)
    jobs.cancel(first["job_id"])
    for _ in range(40):
        if jobs.status(first["job_id"])["state"] == "cancelled": break
        time.sleep(.05)
    assert jobs.status(first["job_id"])["state"] == "cancelled"
    secret_env = {"ANDROID_SIGNING_STORE_PASSWORD":"secret-password"}
    log = jobs._redact(b"output secret-password", secret_env)
    assert b"secret-password" not in log and b"[REDACTED]" in log
    timed = jobs.start_job("p", [sys.executable, "-c", "import time; time.sleep(2)"], timeout=.2)
    for _ in range(40):
        if jobs.status(timed["job_id"])["state"] == "timed_out": break
        time.sleep(.05)
    assert jobs.status(timed["job_id"])["state"] == "timed_out"
    secret = "secret-that-crosses-a-write-boundary"
    code = "import os,sys,time; s=os.environ['ANDROID_SIGNING_STORE_PASSWORD']; sys.stdout.write(s[:12]); sys.stdout.flush(); time.sleep(.05); sys.stdout.write(s[12:])"
    logged = jobs.start_job("p", [sys.executable, "-c", code], {"ANDROID_SIGNING_STORE_PASSWORD": secret}, timeout=2)
    for _ in range(40):
        info = jobs.status(logged["job_id"])
        if info["state"] != "running" and info["state"] != "queued": break
        time.sleep(.05)
    info = jobs.status(logged["job_id"])
    assert info["state"] == "succeeded", (info.get("error"), info.get("log"), info)
    assert secret not in info["log"] and "[REDACTED]" in info["log"]


def test_adb_false_success_and_device_selection(monkeypatch):
    monkeypatch.setattr(adb.process, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, "Failure [install failed]", ""))
    with pytest.raises(RuntimeError): adb.run(["install", "x.apk"])
    monkeypatch.setattr(adb, "devices", lambda: ["one device product:p", "two device product:p"])
    with pytest.raises(ValueError, match="exactly one"): adb.select()
    assert adb.select("one") == "one"


def test_devices_parses_real_adb_output(monkeypatch):
    output = ("* daemon not running; starting now at tcp:5037\n* daemon started successfully\n"
              "List of devices attached\n"
              "192.168.8.20:41233     device product:oriole model:Pixel_6 transport_id:1\n"
              "192.168.8.21:5555      offline transport_id:2\n"
              "adb-1A2B._adb-tls-connect._tcp device product:p model:m transport_id:3\n\n")
    monkeypatch.setattr(adb.process, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, output, ""))
    assert [row.split()[0] for row in adb.devices()] == ["192.168.8.20:41233", "adb-1A2B._adb-tls-connect._tcp"]


@pytest.mark.parametrize("output", ["cannot connect to 192.168.8.20:5555: Connection refused (111)",
                                    "** No activities found to run, monkey aborted."])
def test_exit_zero_failures_are_errors(monkeypatch, output):
    monkeypatch.setattr(adb.process, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, output, ""))
    with pytest.raises(RuntimeError): adb.run(["connect", "x:1"])


def test_list_artifacts_is_not_starved_by_report_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "project_path", lambda _name: tmp_path)
    outputs = tmp_path / "app/build/outputs/apk/debug"; outputs.mkdir(parents=True)
    (outputs / "app-debug.apk").touch()
    reports = tmp_path / "app/build/reports/tests"; reports.mkdir(parents=True)
    (reports / "index.html").touch()
    for number in range(600): (reports / f"asset{number}.css").touch()
    listed = json.loads(asyncio.run(server.list_artifacts("p"))[0].text)
    assert sorted(Path(item["path"]).name for item in listed["artifacts"]) == ["app-debug.apk", "index.html"]


def test_input_text_escape():
    escaped = adb.input_escape("Hi there;$(touch /tmp/x)\n!")
    assert "%s" in escaped and "\\;" in escaped and "\\$" in escaped and "\\(" in escaped


def test_input_text_passes_escaped_value_as_argv(monkeypatch):
    calls = []
    monkeypatch.setattr(adb, "device_run", lambda device, args, *rest: calls.append(args) or "OK")
    monkeypatch.setattr(adb.time, "sleep", lambda s: None)
    asyncio.run(server.input_text("hi; $(id)"))
    assert calls == [["shell", "input", "text", r"hi\;%s\$"], ["shell", "input", "text", r"\(id\)"]]


def test_input_text_types_in_short_chunks(monkeypatch):
    calls = []
    monkeypatch.setattr(adb, "device_run", lambda device, args, *rest: calls.append(args) or "")
    monkeypatch.setattr(adb.time, "sleep", lambda s: None)
    adb.type_text(None, "Cheung%sChau; x")
    assert all(c[:3] == ["shell", "input", "text"] for c in calls)
    assert [c[3] for c in calls] == ["Cheun", "g%sCha", r"u\;%sx"]


def test_keystore_no_overwrite_and_password_not_returned_or_argv(tmp_path, monkeypatch):
    monkeypatch.setattr(keystore, "ROOT", tmp_path)
    captured = {}
    def fake_run(argv, **kwargs):
        captured.update(argv=argv, env=kwargs["env"])
        (tmp_path / "demo.jks").write_text("fake")
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(keystore.process, "run", fake_run)
    monkeypatch.setattr(keystore, "fingerprint", lambda _path: "AA:BB")
    result = keystore.create("demo")
    assert "password" not in json.dumps(result).lower()
    assert captured["env"]["STORE_PASSWORD"] not in captured["argv"]
    assert "-keypass:env" not in captured["argv"]  # PKCS12 would ignore it
    stored = json.loads((tmp_path / "demo.json").read_text())
    assert stored["key_password"] == stored["store_password"]
    assert (tmp_path / "demo.json").stat().st_mode & 0o777 == 0o600
    with pytest.raises(ValueError, match="overwrite"): keystore.create("demo")


class _FakeProc:
    def __init__(self, out=b"", err=b"", code=0):
        import io
        self.stdout, self.stderr, self._code = io.BytesIO(out), io.BytesIO(err), code
    def wait(self, timeout=None): return self._code
    def poll(self): return self._code
    def kill(self): pass


def test_adb_pull_run_as_writes_file_and_uses_argv(tmp_path, monkeypatch):
    monkeypatch.setattr(adb, "PULLS", tmp_path)
    monkeypatch.setattr(adb, "target_args", lambda device=None: ["-s", "emu:5555"])
    captured = {}
    def fake_popen(argv, **kwargs):
        captured["argv"] = argv
        return _FakeProc(b"log line\n" * 100)
    monkeypatch.setattr(adb.subprocess, "Popen", fake_popen)
    result = adb.pull("files/debug.log", package="com.example.app.debug")
    assert captured["argv"] == ["adb", "-s", "emu:5555", "exec-out", "run-as", "com.example.app.debug", "cat", "files/debug.log"]
    assert result["size"] == 900 and Path(result["path"]).read_bytes() == b"log line\n" * 100
    assert Path(result["path"]).parent == tmp_path and Path(result["path"]).name.endswith("-debug.log")


def test_adb_pull_reports_device_error_and_leaves_no_file(tmp_path, monkeypatch):
    monkeypatch.setattr(adb, "PULLS", tmp_path)
    monkeypatch.setattr(adb, "target_args", lambda device=None: [])
    monkeypatch.setattr(adb.subprocess, "Popen", lambda argv, **kw: _FakeProc(b"run-as: package not debuggable: x.y\n"))
    with pytest.raises(RuntimeError, match="not debuggable"):
        adb.pull("files/a", package="x.y")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("remote,package", [("../etc/passwd", "x.y"), ("files/a;id", "x.y"), ("files/$(id)", "x.y"), ("relative/path", None), ("/sdcard/a b", None)])
def test_adb_pull_rejects_unsafe_paths(remote, package):
    with pytest.raises(ValueError):
        adb.pull(remote, package=package)


def test_job_wait_returns_when_job_finishes(monkeypatch):
    states = iter(["queued", "running", "succeeded"])
    calls = []
    def fake_status(job_id, tail_lines=100):
        calls.append(job_id)
        return {"id": job_id, "state": next(states), "log": "BUILD SUCCESSFUL"}
    async def no_sleep(_s): pass
    monkeypatch.setattr(server.jobs, "status", fake_status)
    monkeypatch.setattr(server.asyncio, "sleep", no_sleep)
    out = asyncio.run(server.job_wait("abcdef123456", 30))
    assert len(calls) == 3 and "succeeded" in out[0].text


def test_job_wait_rejects_bad_timeout():
    with pytest.raises(server.ToolError, match="timeout_seconds"):
        asyncio.run(server.job_wait("abcdef123456", 0))


def test_job_writes_state_file_with_tail(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "JOBS", tmp_path / "jobs"); (tmp_path / "jobs").mkdir()
    monkeypatch.setattr(jobs, "JOB_STATES", tmp_path / "states")
    record = {"id": "abcdef123456", "state": "queued", "started": time.time(), "process": None}
    jobs._run_job("abcdef123456", [sys.executable, "-c", "print('BUILD SUCCESSFUL')"], str(tmp_path), os.environ.copy(), 30, record)
    info = json.loads((tmp_path / "states" / "abcdef123456.json").read_text())
    assert info["state"] == "succeeded" and info["returncode"] == 0 and info["log_tail"][-1] == "BUILD SUCCESSFUL"


DUMP = """<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation="0">
<node text="" content-desc="" enabled="true" bounds="[0,0][1080,2400]">
<node text="4 ways to go" content-desc="" enabled="true" bounds="[42,620][500,700]" />
<node text="Best" content-desc="" enabled="true" bounds="[820,620][1000,700]" />
<node text="" content-desc="Bigger map" enabled="true" bounds="[900,1100][1000,1200]" />
<node text="Find journeys" content-desc="" enabled="false" bounds="[70,1150][700,1280]" />
</node></hierarchy>"""


def test_find_nodes_matches_text_and_description():
    found, seen = adb.find_nodes(DUMP, "best")
    assert found == [{"label": "Best", "x": 910, "y": 660, "enabled": True}]
    assert adb.find_nodes(DUMP, "bigger map", exact=True)[0][0]["x"] == 950
    assert "4 ways to go" in seen


def test_tap_text_skips_disabled_and_reports_visible(monkeypatch):
    taps = []
    monkeypatch.setattr(adb, "current_nodes", lambda device, idle_ms=300: (adb.parse_xml(DUMP), False))
    monkeypatch.setattr(adb, "device_run", lambda device, args, *a, **k: taps.append(args) or "")
    out = adb.tap_text(None, "Find journeys", wait_seconds=0)
    assert "error" in out and "Best" in out["visible"] and taps == []
    out = adb.tap_text(None, "ways", wait_seconds=0)
    assert out["tapped"] == "4 ways to go" and taps[-1] == ["shell", "input", "tap", "271", "660"]


def test_adb_push_only_from_testdata_to_safe_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(adb, "TESTDATA", tmp_path)
    (tmp_path / "replay.txt").write_text("22.28,114.15,5\n")
    calls = []
    monkeypatch.setattr(adb, "target_args", lambda device=None: ["-s", "emu:5555"])
    monkeypatch.setattr(adb.subprocess, "run", lambda args, **k: calls.append(args) or subprocess.CompletedProcess(args, 0, "", ""))
    out = adb.push("replay.txt", "/data/local/tmp/replay.txt")
    assert out["to"] == "/data/local/tmp/replay.txt" and calls[-1][-2:] == [str(tmp_path / "replay.txt"), "/data/local/tmp/replay.txt"]
    for local, remote in [("../etc/passwd", "/data/local/tmp/x"), ("replay.txt", "/system/bin/sh"), ("replay.txt", "/data/local/tmp/../x"), ("missing.txt", "/sdcard/x"), ("replay.txt", "/sdcard/")]:
        with pytest.raises(ValueError):
            adb.push(local, remote)


def test_tap_text_prefers_an_exact_match(monkeypatch):
    dump = """<hierarchy><node text="" content-desc="Starting on not sure: change" enabled="true" bounds="[0,100][400,200]" />
<node text="Not sure" content-desc="" enabled="true" bounds="[600,1900][900,2000]" /></hierarchy>"""
    taps = []
    monkeypatch.setattr(adb, "current_nodes", lambda device, idle_ms=300: (adb.parse_xml(dump), False))
    monkeypatch.setattr(adb, "device_run", lambda device, args, *a, **k: taps.append(args) or "")
    assert adb.tap_text(None, "Not sure", wait_seconds=0)["tapped"] == "Not sure"


def _queue_env(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DATA", tmp_path)
    monkeypatch.setattr(jobs, "JOBS", tmp_path / "jobs"); jobs.JOBS.mkdir()
    monkeypatch.setattr(jobs, "JOB_STATES", tmp_path / "states")
    project = tmp_path / "p"; project.mkdir()
    monkeypatch.setattr(jobs, "project_path", lambda _name: project)
    monkeypatch.setattr(jobs, "gradle_properties", lambda: None)
    jobs.CURRENT = None
    jobs.QUEUE.clear()
    return project


def _wait_state(job_id, states, tries=200):
    for _ in range(tries):
        info = jobs.status(job_id)
        if info["state"] in states: return info
        time.sleep(.05)
    return jobs.status(job_id)


def test_queued_jobs_run_in_order_after_the_running_one(tmp_path, monkeypatch):
    project = _queue_env(tmp_path, monkeypatch)
    marker = project / "order.txt"
    write = lambda tag: [sys.executable, "-c", f"open({str(marker)!r}, 'a').write({tag!r})"]
    first = jobs.start_job("p", [sys.executable, "-c", "import time; time.sleep(.4)"], timeout=10)
    second = jobs.start_job("p", write("b"), timeout=10)
    third = jobs.start_job("p", write("c"), timeout=10)
    assert (second["position"], third["position"]) == (1, 2)
    assert jobs.status(third["job_id"])["position"] == 2
    assert "launch" not in jobs.status(third["job_id"])
    assert jobs.queue_info()["queued"] == [{"id": second["job_id"], "project": "p"}, {"id": third["job_id"], "project": "p"}]
    assert _wait_state(third["job_id"], ("succeeded", "failed"))["state"] == "succeeded"
    assert _wait_state(first["job_id"], ("succeeded",))["state"] == "succeeded"
    assert marker.read_text() == "bc"
    assert jobs.queue_info() == {"running": None, "queued": []}
    state = json.loads((tmp_path / "states" / f"{third['job_id']}.json").read_text())
    assert state["state"] == "succeeded" and state["queued_at"] <= state["started"]


def test_cancelled_queued_job_never_runs_and_queue_has_a_limit(tmp_path, monkeypatch):
    project = _queue_env(tmp_path, monkeypatch)
    monkeypatch.setattr(jobs, "MAX_QUEUE", 2)
    marker = project / "ran.txt"
    first = jobs.start_job("p", [sys.executable, "-c", "import time; time.sleep(.4)"], timeout=10)
    skipped = jobs.start_job("p", [sys.executable, "-c", f"open({str(marker)!r}, 'w').write('x')"], timeout=10)
    kept = jobs.start_job("p", ["/bin/true"], timeout=10)
    assert "queue is full" in jobs.start_job("p", ["/bin/true"])["error"]
    assert jobs.cancel(skipped["job_id"])["state"] == "cancelled"
    assert jobs.status(kept["job_id"])["position"] == 1
    assert json.loads((tmp_path / "states" / f"{skipped['job_id']}.json").read_text())["state"] == "cancelled"
    assert _wait_state(kept["job_id"], ("succeeded", "failed"))["state"] == "succeeded"
    assert not marker.exists()
    assert jobs.status(skipped["job_id"])["state"] == "cancelled"
    assert "error" in jobs.cancel(skipped["job_id"])


def test_gradle_properties_keeps_daemon_warm_for_the_configured_time(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "GRADLE_HOME", tmp_path)
    monkeypatch.setattr(jobs, "DAEMON_IDLE_MINUTES", 180)
    jobs.gradle_properties()
    text = (tmp_path / "gradle.properties").read_text()
    assert "org.gradle.daemon.idletimeout=10800000" in text


HELPER_TREE = {"windows": [
    {"type": 1, "layer": 0, "pkg": "com.nicholastoo.hkgo", "nodes": [
        {"d": 0, "b": [0, 0, 1080, 2400], "c": "FrameLayout"},
        {"d": 1, "b": [40, 200, 1040, 320], "c": "EditText", "ed": 1, "h": "Where to?", "i": "com.nicholastoo.hkgo:id/to", "f": 1},
        {"d": 1, "b": [40, 400, 540, 500], "c": "View", "k": 1},
        {"d": 2, "b": [60, 420, 520, 480], "c": "TextView", "t": "Find journeys"},
        {"d": 1, "b": [600, 400, 1040, 500], "c": "Switch", "ck": 1, "t": "Step-free"},
        {"d": 1, "b": [900, 1100, 1000, 1200], "c": "ImageButton", "k": 1, "s": "Bigger map", "off": 1},
        {"d": 1, "b": [0, 0, 0, 0], "c": "TextView", "t": "Zero size"},
        {"d": 1, "b": [0, 600, 1080, 2000], "c": "RecyclerView", "sc": 1}]},
    {"type": 3, "layer": 1, "pkg": "com.android.systemui", "nodes": [{"d": 0, "b": [0, 0, 200, 130], "t": "5:05"}]},
    {"type": 2, "layer": 2, "pkg": "com.google.android.inputmethod.latin", "nodes": [{"d": 0, "b": [0, 1600, 1080, 2400], "t": "q"}]}]}


def test_compact_lists_useful_elements_with_tap_points():
    nodes = adb.flatten(HELPER_TREE)
    assert nodes[0]["text"] == "q"  # top-most window (the keyboard) first
    out = adb.compact(nodes)
    lines = out.splitlines()
    assert lines[0].startswith("app: com.nicholastoo.hkgo | keyboard shown") and "1 system-bar elements hidden" in lines[0]
    assert '540,260 edit hint "Where to?" #to [focused]' in lines
    assert '290,450 btn "Find journeys"' in lines  # the label (as a button), not its unlabelled clickable parent
    assert sum(line.startswith("290,450 ") for line in lines) == 1
    assert '820,450 switch "Step-free" [on]' in lines and '950,1150 btn "Bigger map" [off]' in lines
    assert any(line.startswith("540,1300 scroll") for line in lines)
    assert "Zero size" not in out and '"q"' not in out and "5:05" not in out
    assert "5:05" in adb.compact(nodes, include_system=True)


def test_compose_label_takes_click_and_disabled_state_from_its_parent(monkeypatch):
    dump = """<hierarchy><node text="" clickable="true" enabled="false" bounds="[0,0][400,100]">
<node text="Find journeys" clickable="false" enabled="true" bounds="[20,20][380,80]" /></node>
<node text="" clickable="true" enabled="true" bounds="[0,200][400,300]">
<node text="Update" clickable="false" enabled="true" bounds="[20,220][380,280]" /></node></hierarchy>"""
    lines = adb.compact(adb.parse_xml(dump)).splitlines()
    assert '200,50 btn "Find journeys" [off]' in lines and '200,250 btn "Update"' in lines
    taps = []
    monkeypatch.setattr(adb, "current_nodes", lambda device, idle_ms=300: (adb.parse_xml(dump), False))
    monkeypatch.setattr(adb, "device_run", lambda device, args, *a, **k: taps.append(args) or "")
    assert "error" in adb.tap_text(None, "Find journeys", wait_seconds=0) and taps == []


def test_parse_xml_matches_helper_shape():
    nodes = adb.parse_xml(DUMP)
    assert [n["text"] or n["desc"] for n in nodes if n["text"] or n["desc"]] == ["4 ways to go", "Best", "Bigger map", "Find journeys"]
    assert nodes[1]["depth"] == 1 and nodes[4]["enabled"] is False


def test_current_nodes_falls_back_to_uiautomator(monkeypatch):
    import uihelper
    monkeypatch.setattr(adb, "UI_HELPER", True)
    monkeypatch.setattr(uihelper, "nodes", lambda device, idle_ms=300: HELPER_TREE)
    nodes, fast = adb.current_nodes(None)
    assert fast and any(n["desc"] == "Bigger map" for n in nodes)
    def broken(device, idle_ms=300): raise RuntimeError("no UiAutomation")
    monkeypatch.setattr(uihelper, "nodes", broken)
    monkeypatch.setattr(adb, "_dump", lambda device: DUMP)
    nodes, fast = adb.current_nodes(None)
    assert not fast and adb.match_nodes(nodes, "best")[0][0]["label"] == "Best"


def test_wait_for_text_appears_and_goes(monkeypatch):
    screens = iter([DUMP.replace("Best", "Loading"), DUMP])
    monkeypatch.setattr(adb, "current_nodes", lambda device, idle_ms=300: (adb.parse_xml(next(screens)), True))
    monkeypatch.setattr(adb.time, "sleep", lambda s: None)
    assert adb.wait_for_text(None, "Best")["found"] == "Best"
    monkeypatch.setattr(adb, "current_nodes", lambda device, idle_ms=300: (adb.parse_xml(DUMP), True))
    assert adb.wait_for_text(None, "Loading", gone=True)["gone"] == "Loading"
    out = adb.wait_for_text(None, "Best", gone=True, timeout_seconds=0)
    assert "still shown" in out["error"]


def test_uihelper_source_hash_is_stable_and_build_needs_sdk(monkeypatch, tmp_path):
    import uihelper
    assert uihelper.source_hash() == uihelper.source_hash() and len(uihelper.source_hash()) == 12
    monkeypatch.setattr(uihelper, "OUT", tmp_path / "out")
    monkeypatch.setattr(uihelper, "ANDROID_HOME", tmp_path / "sdk")
    with pytest.raises(RuntimeError, match="build-tools"):
        uihelper.build()


def test_emulator_reset_reconnects_until_the_host_answers(monkeypatch):
    answers = iter(["", "error: device offline", "OK 2026-12-18T09:30:00Z"])
    calls = []
    monkeypatch.setattr(adb, "select", lambda device=None: "192.168.8.37:5555")
    monkeypatch.setattr(adb, "device_run", lambda *a, **k: calls.append(a[1]) or "")
    def run(args, *a, **k):
        if args[0] == "connect": calls.append("connect"); return "connected"
        return next(answers)
    monkeypatch.setattr(adb, "run", run)
    monkeypatch.setattr(adb.time, "sleep", lambda s: None)
    out = adb.emulator_reset(None)
    assert out["result"].startswith("OK") and calls.count("connect") == 2
    assert "touch /data/local/tmp/reset-to-clean" in calls[0][1]
    monkeypatch.setattr(adb, "select", lambda device=None: "emulator-5554")
    with pytest.raises(ValueError):
        adb.emulator_reset(None)


def test_shell_instrument_and_connected_tests_stop_the_helper(monkeypatch):
    import uihelper
    stopped = []
    monkeypatch.setattr(uihelper, "stop", lambda device=None: stopped.append(device) or True)
    monkeypatch.setattr(server.adb, "device_subprocess", lambda *a, **k: subprocess.CompletedProcess(a, 0, "ok", ""))
    asyncio.run(server.adb_shell("am instrument -w x/y"))
    asyncio.run(server.adb_shell("ls"))
    assert stopped == [None]


def test_ui_steps_run_in_order_and_stop_at_the_first_failure(monkeypatch):
    calls = []
    monkeypatch.setattr(adb, "tap_text", lambda d, text, *a: calls.append(("tap_text", text)) or ({"tapped": text} if text != "Missing" else {"error": "No enabled element"}))
    monkeypatch.setattr(adb, "wait_for_text", lambda d, text, *a: calls.append(("wait_for", text)) or {"found": text})
    monkeypatch.setattr(adb, "type_text", lambda d, text: calls.append(("type", text)))
    monkeypatch.setattr(adb, "device_run", lambda d, args, *a, **k: calls.append(tuple(args)) or "")
    monkeypatch.setattr(adb.time, "sleep", lambda s: None)
    out = adb.run_steps(None, [{"tap_text": "To"}, {"type": "Peak"}, {"key": "enter"}, {"back": True}, {"wait_for": "The Peak"},
                               {"tap_text": "Missing"}, {"tap_text": "Never"}])
    assert out["failed_at"] == 6 and len(out["steps"]) == 6
    assert ("shell", "input", "keyevent", "KEYCODE_ENTER") in calls and ("shell", "input", "keyevent", "KEYCODE_BACK") in calls
    assert ("tap_text", "Never") not in calls
    for bad in ([], [{"tap": [1, 2], "type": "x"}], [{"nope": 1}], [{"key": "A;rm"}], [{"tap_text": "x"}] * 31):
        with pytest.raises(ValueError):
            adb.run_steps(None, bad)


RAW_RUN = """INSTRUMENTATION_STATUS: class=com.x.SmokeTest
INSTRUMENTATION_STATUS: current=1
INSTRUMENTATION_STATUS: test=opensHome
INSTRUMENTATION_STATUS_CODE: 1
INSTRUMENTATION_STATUS: class=com.x.SmokeTest
INSTRUMENTATION_STATUS: test=opensHome
INSTRUMENTATION_STATUS_CODE: 0
INSTRUMENTATION_STATUS: class=com.x.SmokeTest
INSTRUMENTATION_STATUS: stack=java.lang.AssertionError: expected Results
	at com.x.SmokeTest.search(SmokeTest.kt:42)
	at java.lang.reflect.Method.invoke(Native Method)
INSTRUMENTATION_STATUS: test=search
INSTRUMENTATION_STATUS_CODE: -2
INSTRUMENTATION_STATUS: class=com.x.SmokeTest
INSTRUMENTATION_STATUS: test=skipped
INSTRUMENTATION_STATUS_CODE: -3
INSTRUMENTATION_RESULT: stream=
Time: 12.3
INSTRUMENTATION_CODE: -1
"""


def test_test_run_summary_counts_and_failures():
    import testrun
    out = testrun.parse(RAW_RUN)
    assert (out["passed"], out["failed"], out["ignored"]) == (1, 1, 1)
    assert out["failures"][0]["test"] == "com.x.SmokeTest#search"
    assert out["failures"][0]["message"] == "java.lang.AssertionError: expected Results"
    assert out["failures"][0]["stack"][0] == "at com.x.SmokeTest.search(SmokeTest.kt:42)"
    crashed = testrun.parse("INSTRUMENTATION_RESULT: shortMsg=Process crashed.\nINSTRUMENTATION_CODE: 0\n")
    assert crashed["crash"] == "Process crashed."
    assert "note" in testrun.parse("garbage")


def test_test_runner_is_found_from_app_or_test_package(monkeypatch):
    import testrun
    listing = ("instrumentation:com.x.debug.test/androidx.test.runner.AndroidJUnitRunner (target=com.x.debug)\n"
               "instrumentation:com.nicholastoo.uihelper/com.nicholastoo.uihelper.Server (target=com.nicholastoo.uihelper)\n")
    monkeypatch.setattr(adb, "device_run", lambda *a, **k: listing)
    assert testrun.pick(None, "com.x.debug")[0] == "com.x.debug.test"
    assert testrun.pick(None, "com.x.debug.test")[1] == "androidx.test.runner.AndroidJUnitRunner"
    with pytest.raises(ValueError, match="none"):
        testrun.pick(None, "com.y")


def test_install_skips_an_apk_the_device_already_has(monkeypatch, tmp_path):
    import hashlib
    apk = tmp_path / "app.apk"
    apk.write_bytes(b"apk bytes")
    digest = hashlib.sha256(b"apk bytes").hexdigest()
    calls = []
    def run(device, args, *a, **k):
        calls.append(args)
        if args[1:3] == ["pm", "path"]: return "package:/data/app/~~a/com.x-b/base.apk"
        if args[1] == "sha256sum": return f"{on_device}  /data/app/~~a/com.x-b/base.apk"
        return "Success"
    monkeypatch.setattr(adb, "apk_package", lambda apk: "com.x")
    monkeypatch.setattr(adb, "device_run", run)
    on_device = digest
    assert adb.install(None, apk).startswith("Skipped") and not any(c[0] == "install" for c in calls)
    assert adb.install(None, apk, force=True) == "Success" and calls[-1][0] == "install"
    on_device = "0" * 64
    assert adb.install(None, apk, grant=True) == "Success" and calls[-1] == ["install", "-t", "-r", "-g", str(apk)]


def test_project_file_accepts_paths_relative_to_the_projects_root(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "PROJECTS", tmp_path)
    (tmp_path / "p" / "out").mkdir(parents=True)
    (tmp_path / "p" / "out" / "a.apk").write_bytes(b"x")
    assert paths.project_file("p/out/a.apk") == (tmp_path / "p" / "out" / "a.apk").resolve()
    assert paths.project_file(str(tmp_path / "p" / "out" / "a.apk")).name == "a.apk"
    with pytest.raises(ValueError):
        paths.project_file("../../etc/passwd")
