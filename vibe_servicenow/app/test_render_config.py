"""Tests for the Vibe config generator.

The two schema tests run against the exact Vibe and bridge versions the image
pins (requirements-dev.txt), so a version bump that renames a setting or a
tool fails here rather than in the user's terminal.
"""

from __future__ import annotations

import asyncio
import json
import tomllib

import pytest

import render_config as rc


def load(options: dict) -> dict:
    return tomllib.loads(rc.render(options))


def test_defaults_ask_for_writes_and_run_reads():
    cfg = load({})
    tools = cfg["tools"]
    for t in rc.READ_TOOLS:
        assert tools[f"servicenow_{t}"]["permission"] == "always"
    for t in rc.WRITE_TOOLS:
        assert tools[f"servicenow_{t}"]["permission"] == "ask"
    assert tools["servicenow_delete_record"]["permission"] == "ask"
    assert cfg["mcp_servers"][0]["disabled_tools"] == []


def test_no_mode_can_skip_prompts():
    cfg = load({})
    assert cfg["enable_auto_approve"] is False
    assert cfg["smart_approve_available"] is False
    assert cfg["bypass_tool_permissions"] is False
    assert cfg["default_approval_policy"] == "ask"
    assert cfg["enable_telemetry"] is False
    assert cfg["enable_auto_update"] is False


def test_deletes_blocked_when_off():
    cfg = load({"allow_delete": False})
    assert cfg["tools"]["servicenow_delete_record"]["permission"] == "never"
    assert cfg["mcp_servers"][0]["disabled_tools"] == ["delete_record"]


def test_local_tools_off_by_default_and_toggle():
    off = load({})["disabled_tools"]
    for t in rc.LOCAL_TOOLS + rc.ALWAYS_OFF:
        assert t in off
    on = load({"enable_local_tools": True})["disabled_tools"]
    assert not set(rc.LOCAL_TOOLS) & set(on)
    assert set(rc.ALWAYS_OFF) <= set(on)


def test_no_secrets_in_config():
    options = {
        "mistral_api_key": "MISTRAL-SECRET",
        "servicenow_instance_url": "https://dev1.service-now.com",
        "servicenow_username": "admin",
        "servicenow_password": "SN-SECRET\"]\n[evil]",
    }
    text = rc.render(options)
    assert "MISTRAL-SECRET" not in text
    assert "SN-SECRET" not in text
    server = tomllib.loads(text)["mcp_servers"][0]
    assert server["command"] == "/usr/local/bin/sn-mcp"
    assert "env" not in server


def test_model_is_optional_and_escaped():
    assert "active_model" not in load({"model": "  "})
    assert load({"model": 'odd"name'})["active_model"] == 'odd"name'


def test_main_writes_file(tmp_path):
    opts = tmp_path / "options.json"
    opts.write_text(json.dumps({"allow_delete": True}))
    out = tmp_path / "home" / "config.toml"
    assert rc.main(["x", str(opts), str(out)]) == 0
    assert tomllib.loads(out.read_text())["mcp_servers"][0]["name"] == "servicenow"


def test_config_validates_against_pinned_vibe(tmp_path, monkeypatch):
    # Keep Vibe away from any real ~/.vibe on the machine running the tests.
    monkeypatch.setenv("VIBE_HOME", str(tmp_path / "vibe-home"))
    schema = pytest.importorskip("vibe.core.config.vibe_schema")
    harness = pytest.importorskip("vibe.core.config.harness_files._harness_manager")
    # Vibe sets this up at start-up; validating the config loads the system prompt through it.
    harness.init_harness_files_manager()
    for options in ({}, {"allow_delete": False, "enable_local_tools": True, "model": "x"}):
        cfg = schema.VibeConfigSchema.model_validate(load(options))
        server = cfg.mcp_servers[0]
        assert server.transport == "stdio"
        assert server.argv() == ["/usr/local/bin/sn-mcp"]
        assert cfg.enable_auto_approve is False


def test_tool_lists_match_pinned_bridge():
    pytest.importorskip("servicenow_mcp")
    fastmcp = pytest.importorskip("fastmcp")
    import servicenow_mcp.tools.cmdb_tools  # noqa: F401  (registers tools)
    import servicenow_mcp.tools.system_tools  # noqa: F401
    import servicenow_mcp.tools.table_tools  # noqa: F401
    import servicenow_mcp.tools.update_set_tools  # noqa: F401
    from servicenow_mcp.server import mcp

    async def list_tools():
        async with fastmcp.Client(mcp) as client:
            return await client.list_tools()

    tools = asyncio.run(list_tools())
    names = {t.name for t in tools}
    ours = set(rc.READ_TOOLS) | set(rc.WRITE_TOOLS) | {rc.DELETE_TOOL}
    assert names == ours
    for t in tools:
        read_only = bool(t.annotations and t.annotations.readOnlyHint)
        assert read_only == (t.name in rc.READ_TOOLS), t.name


def test_terminal_is_ingress_only():
    """ttyd binds loopback; nginx on the ingress port admits only the ingress proxy."""
    from pathlib import Path

    app = Path(__file__).resolve().parent.parent
    run = (app / "rootfs/etc/services.d/vibe/run").read_text()
    assert "ttyd --interface lo --port 7682" in run
    assert "7681" not in run.split("exec ttyd", 1)[1]
    gate = (app / "rootfs/etc/services.d/nginx/run").read_text()
    assert "nginx -c /etc/ha-ingress/nginx.conf" in gate and "daemon off;" in gate
    conf = (app / "rootfs/etc/ha-ingress/nginx.conf").read_text()
    rules = [l.strip() for l in conf.splitlines() if l.strip().startswith(("allow", "deny"))]
    assert rules == ["allow 172.30.32.2;", "allow 127.0.0.1;", "deny all;"]
    assert "listen 7681;" in conf and "proxy_pass http://127.0.0.1:7682;" in conf
    assert "nginx" in (app / "Dockerfile").read_text()
