import asyncio

from aiohttp.test_utils import TestClient, TestServer

from web import make_app


def run(coro):
    return asyncio.run(coro)


async def _client(allowed, **kw):
    app = make_app(lambda: {"status": "Busy"}, allowed=allowed, **kw)
    client = TestClient(TestServer(app))
    await client.start_server()
    return client


def test_ingress_only():
    async def go():
        client = await _client(allowed=("172.30.32.2",))
        try:
            for path in ("/", "/api/status", "/websockify"):
                resp = await client.get(path)
                assert resp.status == 403, path
        finally:
            await client.close()
    run(go())


def test_status_and_index():
    async def go():
        client = await _client(allowed=("127.0.0.1",))
        try:
            resp = await client.get("/api/status")
            assert resp.status == 200
            assert (await resp.json()) == {"status": "Busy"}
            resp = await client.get("/")
            assert resp.status == 200
            # noVNC resolves its path against novnc/vnc.html: must go up one level.
            assert 'encodeURIComponent("../websockify")' in await resp.text()
        finally:
            await client.close()
    run(go())


def test_websocket_proxies_to_vnc():
    async def go():
        received = []

        async def fake_vnc(reader, writer):
            writer.write(b"RFB 003.008\n")
            await writer.drain()
            received.append(await reader.read(100))
            writer.close()

        server = await asyncio.start_server(fake_vnc, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        client = await _client(allowed=("127.0.0.1",), vnc_port=port)
        try:
            ws = await client.ws_connect("/websockify")
            msg = await ws.receive_bytes()
            assert msg == b"RFB 003.008\n"
            await ws.send_bytes(b"RFB 003.008\n")
            for _ in range(50):
                if received:
                    break
                await asyncio.sleep(0.02)
            assert received == [b"RFB 003.008\n"]
            await ws.close()
        finally:
            await client.close()
            server.close()
    run(go())
