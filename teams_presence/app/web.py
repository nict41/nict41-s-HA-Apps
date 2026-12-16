"""The sidebar page: status at the top, the app's browser below (noVNC).

Only Home Assistant's ingress proxy may connect. The VNC server listens on
loopback with no password, so this gate is what stops other apps on the
internal network from seeing or driving the signed-in browser.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Callable

from aiohttp import WSMsgType, web

log = logging.getLogger(__name__)

INGRESS_PROXY = "172.30.32.2"
STATIC = Path(__file__).parent / "static"
NOVNC = Path("/usr/share/novnc")


def make_app(
    status: Callable[[], dict],
    allowed: tuple[str, ...] = (INGRESS_PROXY,),
    vnc_port: int = 5900,
    novnc_dir: Path = NOVNC,
) -> web.Application:
    @web.middleware
    async def gate(request: web.Request, handler):
        if request.remote not in allowed:
            log.warning("Refused a connection from %s (not the ingress proxy)", request.remote)
            raise web.HTTPForbidden(text="Open this app from the Home Assistant sidebar.")
        return await handler(request)

    async def index(request: web.Request) -> web.FileResponse:
        return web.FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})

    async def api_status(request: web.Request) -> web.Response:
        return web.json_response(status(), headers={"Cache-Control": "no-store"})

    async def websockify(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(protocols=("binary",), max_msg_size=0)
        await ws.prepare(request)
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", vnc_port)
        except OSError as err:
            log.warning("Browser view not ready: %s", err)
            await ws.close(message=b"browser view not ready")
            return ws
        log.info("Browser view opened")

        async def to_browser() -> None:
            try:
                while data := await reader.read(65536):
                    await ws.send_bytes(data)
            except (ConnectionError, RuntimeError):
                pass
            await ws.close()

        pump = asyncio.create_task(to_browser())
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    writer.write(msg.data)
                    await writer.drain()
                elif msg.type == WSMsgType.ERROR:
                    break
        except ConnectionError:
            pass
        finally:
            pump.cancel()
            writer.close()
            log.info("Browser view closed")
        return ws

    app = web.Application(middlewares=[gate])
    app.router.add_get("/", index)
    app.router.add_get("/api/status", api_status)
    app.router.add_get("/websockify", websockify)
    # Where noVNC's page looks by default; registered before the static files.
    app.router.add_get("/novnc/websockify", websockify)
    if novnc_dir.is_dir():
        app.router.add_static("/novnc/", novnc_dir)
    return app
