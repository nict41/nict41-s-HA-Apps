"""Minimal Chrome DevTools Protocol client over the loopback debugging port."""

from __future__ import annotations

import asyncio
import itertools
import json
import logging

import aiohttp

log = logging.getLogger(__name__)


class CDPError(Exception):
    pass


def pick_page(targets: list[dict]) -> dict | None:
    """The tab to read: a Teams or sign-in tab if there is one, else any page."""
    pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
    for t in pages:
        url = t.get("url", "")
        if "teams." in url or "login." in url:
            return t
    return pages[0] if pages else None


class CDP:
    def __init__(self, port: int = 9222) -> None:
        self.port = port
        self._session: aiohttp.ClientSession | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._ids = itertools.count(1)
        self._lock = asyncio.Lock()

    async def _connect(self) -> None:
        if self._session is None:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
        async with self._session.get(f"http://127.0.0.1:{self.port}/json") as resp:
            targets = await resp.json(content_type=None)
        target = pick_page(targets)
        if target is None:
            raise CDPError("no browser tab open")
        self._ws = await self._session.ws_connect(
            target["webSocketDebuggerUrl"], max_msg_size=0, heartbeat=30
        )

    async def close(self) -> None:
        if self._ws is not None:
            await self._ws.close()
            self._ws = None
        if self._session is not None:
            await self._session.close()
            self._session = None

    async def call(self, method: str, params: dict | None = None, timeout: float = 15) -> dict:
        async with self._lock:
            if self._ws is None or self._ws.closed:
                await self._connect()
            assert self._ws is not None
            msg_id = next(self._ids)
            await self._ws.send_str(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
            try:
                async with asyncio.timeout(timeout):
                    while True:
                        msg = await self._ws.receive()
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            raise CDPError(f"connection to browser ended ({msg.type.name})")
                        data = json.loads(msg.data)
                        if data.get("id") == msg_id:
                            if "error" in data:
                                raise CDPError(data["error"].get("message", "error"))
                            return data.get("result", {})
            except (CDPError, TimeoutError, aiohttp.ClientError):
                await self._ws.close()
                self._ws = None
                raise

    async def evaluate(self, expression: str):
        result = await self.call(
            "Runtime.evaluate", {"expression": expression, "returnByValue": True}
        )
        if "exceptionDetails" in result:
            raise CDPError(result["exceptionDetails"].get("text", "script error"))
        return result.get("result", {}).get("value")

    async def reload(self) -> None:
        await self.call("Page.reload", {"ignoreCache": False})

    async def navigate(self, url: str) -> None:
        await self.call("Page.navigate", {"url": url})
