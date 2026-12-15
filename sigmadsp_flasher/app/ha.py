"""Home Assistant Supervisor API helper.

Used only to publish the add-on's own state back to HA as a sensor, so the
last flash result is visible on a dashboard and to anything driving HA
(including an MCP client). Written with urllib rather than a third-party
HTTP client to keep the dependency list to what the web server needs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import urllib.error
import urllib.request
from typing import Any, Optional

LOG = logging.getLogger("sigmadsp.ha")

SUPERVISOR_API = "http://supervisor/core/api"


def _post(entity_id: str, payload: dict, token: str) -> None:
    req = urllib.request.Request(
        f"{SUPERVISOR_API}/states/{entity_id}",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10):
        pass


async def set_state(entity_id: str, state: Any, attributes: Optional[dict] = None) -> bool:
    """Best-effort state publish. Returns False rather than raising - a
    missing token or an HA restart must never fail a flash."""
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        return False
    payload = {"state": str(state)[:255], "attributes": attributes or {}}
    try:
        await asyncio.to_thread(_post, entity_id, payload, token)
        return True
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        LOG.warning("HA state update failed: %s", exc)
        return False
