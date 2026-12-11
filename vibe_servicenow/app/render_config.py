#!/usr/bin/env python3
"""Write Mistral Vibe's config.toml from the app options.

The generated file never holds a secret. The Mistral key reaches Vibe as an
environment variable, and the ServiceNow credentials are read by the
``sn-mcp`` wrapper straight from the app options when Vibe starts the bridge.

Approval rules (per tool, ``servicenow_<tool>``):

* read tools run without asking;
* create, update and update-set tools always ask;
* ``delete_record`` asks, or is blocked outright when deletes are off.

Auto-approve (YOLO) and smart-approve are switched off so no mode can skip
those prompts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SERVER = "servicenow"

READ_TOOLS = (
    "list_records",
    "get_record",
    "aggregate_records",
    "list_ci",
    "get_ci",
    "get_ci_relationships",
    "get_system_properties",
    "get_current_user",
    "get_table_schema",
    "find_references",
    "list_update_sets",
    "get_update_set",
    "list_update_set_changes",
)

WRITE_TOOLS = (
    "create_record",
    "update_record",
    "create_ci",
    "update_ci",
    "create_update_set",
    "set_current_update_set",
)

DELETE_TOOL = "delete_record"

# Vibe's own tools that touch the container: off unless the user enables them,
# because they could read the bridge's credentials and call the PDI directly,
# around the approval prompts.
LOCAL_TOOLS = ("bash", "read_file", "write_file", "edit", "grep")
# Tools that reach outside the container on their own.
ALWAYS_OFF = ("web_fetch", "web_search")


def tool_name(tool: str) -> str:
    return f"{SERVER}_{tool}"


def toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        # JSON string escapes are valid TOML basic-string escapes.
        return json.dumps(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    raise TypeError(f"unsupported TOML value: {value!r}")


def tool_permissions(options: dict[str, Any]) -> dict[str, str]:
    perms = {tool_name(t): "always" for t in READ_TOOLS}
    perms.update({tool_name(t): "ask" for t in WRITE_TOOLS})
    perms[tool_name(DELETE_TOOL)] = "ask" if options.get("allow_delete", True) else "never"
    return perms


def disabled_tools(options: dict[str, Any]) -> list[str]:
    tools = list(ALWAYS_OFF)
    if not options.get("enable_local_tools", False):
        tools.extend(LOCAL_TOOLS)
    return tools


def render(options: dict[str, Any], mcp_command: str = "/usr/local/bin/sn-mcp") -> str:
    lines = [
        "# Generated at every app start from the app options. Edits here are lost.",
        "# Put your own instructions in /addon_configs/<app>/AGENTS.md instead.",
    ]
    model = (options.get("model") or "").strip()
    if model:
        lines.append(f"active_model = {toml_value(model)}")
    top: dict[str, Any] = {
        "default_agent": "default",
        "default_approval_policy": "ask",
        "enable_auto_approve": False,
        "smart_approve_available": False,
        "bypass_tool_permissions": False,
        "enable_telemetry": False,
        "enable_update_checks": False,
        "enable_auto_update": False,
        "enable_notifications": False,
        "enable_connectors": False,
        "enable_mcp": True,
        "disabled_tools": disabled_tools(options),
    }
    lines += [f"{k} = {toml_value(v)}" for k, v in top.items()]

    for name, perm in tool_permissions(options).items():
        lines += ["", f"[tools.{name}]", f"permission = {toml_value(perm)}"]

    disabled = []
    if not options.get("allow_delete", True):
        disabled.append(DELETE_TOOL)
    lines += [
        "",
        "[[mcp_servers]]",
        f"name = {toml_value(SERVER)}",
        'transport = "stdio"',
        f"command = {toml_value(mcp_command)}",
        "startup_timeout_sec = 60.0",
        "tool_timeout_sec = 120.0",
        "sampling_enabled = false",
        f"disabled_tools = {toml_value(disabled)}",
        (
            "prompt = "
            + toml_value(
                "Tools for the user's ServiceNow Personal Developer Instance (PDI). "
                "Before changing configuration records, check which update set is "
                "current and ask the user which one to use."
            )
        ),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: render_config.py <options.json> <config.toml>", file=sys.stderr)
        return 2
    options = json.loads(Path(argv[1]).read_text())
    out = Path(argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(render(options))
    tmp.replace(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
