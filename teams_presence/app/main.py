"""Teams Presence: run the browser, read your status, publish it.

Processes, all children of this one:
  Xvfb :99           virtual display for the browser
  chromium           Teams web, profile in /data/chromium, DevTools on loopback
  x11vnc             shows the display to the sidebar page (loopback only)
The sidebar page and the status loop run here, on asyncio.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from aiohttp import web

from cdp import CDP
from mqtt_bridge import MqttBridge
from presence import PAGE_SCRIPT, UNKNOWN, Presence, is_sign_in_page, is_teams_page, parse_page
from web import make_app

DEBUG = os.environ.get("DEBUG", "false") == "true"
logging.basicConfig(
    level=logging.DEBUG if DEBUG else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
log = logging.getLogger("teams_presence")

TEAMS_URL = os.environ.get("TEAMS_URL", "https://teams.microsoft.com/v2/")
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "5"))
RELOAD_HOURS = int(os.environ.get("RELOAD_HOURS", "1"))
PROFILE = Path(os.environ.get("PROFILE_DIR", "/data/chromium"))
DISPLAY = ":99"
WIDTH, HEIGHT = 1280, 800
RUN_AS = "teams"
# Reload when Teams has shown no status for this long (stuck or crashed tab).
STUCK_SECONDS = 300
# Teams web can keep showing "In a call" (or a meeting) after it has ended, e.g. when the call was on
# another device. A busy status unchanged for this long is checked by reloading the page.
STALE_BUSY_SECONDS = int(os.environ.get("STALE_BUSY_MINUTES", "30")) * 60
# After a reload the app starts, the page shows no status for a few seconds. The last status is kept
# for up to this long, so a reload doesn't flash "Unknown" into Home Assistant.
HOLD_SECONDS = 90


def chromium_binary() -> str:
    for name in ("chromium", "chromium-browser"):
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit("chromium not found")


def chromium_args(url: str) -> list[str]:
    return [
        chromium_binary(),
        # The container has no user namespaces for Chromium's sandbox; it
        # runs as an unprivileged user instead.
        "--no-sandbox",
        f"--user-data-dir={PROFILE}",
        "--remote-debugging-port=9222",
        "--remote-debugging-address=127.0.0.1",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--mute-audio",
        "--password-store=basic",
        "--disable-features=Translate,MediaRouter,OptimizationHints",
        "--window-position=0,0",
        f"--window-size={WIDTH},{HEIGHT}",
        "--start-maximized",
        url,
    ]


class Supervisor:
    """Start the display, browser and VNC server; restart any that exit."""

    def __init__(self) -> None:
        self.procs: dict[str, subprocess.Popen] = {}
        self.stopping = False

    def _spawn(self, name: str, args: list[str]) -> None:
        env = {**os.environ, "DISPLAY": DISPLAY, "HOME": "/home/teams"}
        # Keep MQTT credentials out of the children.
        for key in ("MQTT_USER", "MQTT_PASS", "SUPERVISOR_TOKEN", "HASSIO_TOKEN"):
            env.pop(key, None)
        log.info("Starting %s", name)
        self.procs[name] = subprocess.Popen(
            args,
            env=env,
            user=RUN_AS,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL if not DEBUG else None,
        )

    def start_xvfb(self) -> None:
        for lock in (Path("/tmp/.X99-lock"), Path("/tmp/.X11-unix/X99")):
            lock.unlink(missing_ok=True)
        self._spawn("xvfb", ["Xvfb", DISPLAY, "-screen", "0", f"{WIDTH}x{HEIGHT}x24", "-nolisten", "tcp"])

    def start_chromium(self) -> None:
        PROFILE.mkdir(parents=True, exist_ok=True)
        shutil.chown(PROFILE, RUN_AS, RUN_AS)
        # A crash or hard stop leaves these behind and Chromium then refuses to start.
        for name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
            (PROFILE / name).unlink(missing_ok=True)
        self._spawn("chromium", chromium_args(TEAMS_URL))

    def start_vnc(self) -> None:
        self._spawn(
            "x11vnc",
            ["x11vnc", "-display", DISPLAY, "-rfbport", "5900", "-localhost", "-nopw",
             "-forever", "-shared", "-quiet", "-noxdamage"],
        )

    async def run(self) -> None:
        self.start_xvfb()
        await asyncio.sleep(1)
        self.start_chromium()
        self.start_vnc()
        starters = {"xvfb": self.start_xvfb, "chromium": self.start_chromium, "x11vnc": self.start_vnc}
        while not self.stopping:
            await asyncio.sleep(3)
            for name, proc in list(self.procs.items()):
                if proc.poll() is not None and not self.stopping:
                    log.warning("%s exited (code %s); restarting", name, proc.returncode)
                    await asyncio.sleep(2)
                    starters[name]()

    def stop(self) -> None:
        self.stopping = True
        for proc in self.procs.values():
            if proc.poll() is None:
                proc.terminate()
        for proc in self.procs.values():
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


class Reader:
    """Read the status from the page every POLL_SECONDS and publish changes."""

    def __init__(self, bridge: MqttBridge) -> None:
        self.bridge = bridge
        self.cdp = CDP()
        self.presence: Presence = UNKNOWN
        self.updated: float | None = None
        self.last_found = time.monotonic()
        self.last_reload = time.monotonic()
        self.status_since = time.monotonic()    # when presence.status last changed
        self.hold_until = 0.0                   # keep the last status until then (see HOLD_SECONDS)
        self._last_labels: list[str] | None = None
        self._last_call: tuple | None = None
        self._last_url_kind = ""

    def status(self) -> dict:
        p = self.presence
        return {
            "status": p.status,
            "availability": p.availability,
            "signed_in": p.signed_in,
            "in_call": p.in_call,
            "out_of_office": p.out_of_office,
            "ringing": p.ringing,
            "caller": p.caller,
            "updated": self.updated,
        }

    async def _read_once(self) -> None:
        page = await self.cdp.evaluate(PAGE_SCRIPT)
        url = (page or {}).get("url", "")
        labels = (page or {}).get("labels") or []
        kind = "sign-in" if is_sign_in_page(url) else "teams" if is_teams_page(url) else "other"
        if kind != self._last_url_kind:
            log.info("Browser is on a %s page", kind)
            self._last_url_kind = kind
        new = parse_page(page)

        if labels != self._last_labels:
            self._last_labels = labels
            if new.signed_in is None and kind == "teams" and labels:
                # Teams loaded but nothing we recognise: log what is there.
                log.warning("No status found in labels: %s", labels)
            else:
                log.debug("Labels (%s): %s", (page or {}).get("source"), labels)

        # Call-capture log: what the page shows around a call, so detection can be checked
        # against a real incoming call (and fixed if Teams labels it differently).
        call = (page or {}).get("call") or {}
        snapshot = (bool(call.get("found")), tuple(call.get("strings") or []), tuple(call.get("hints") or []))
        if snapshot != self._last_call:
            self._last_call = snapshot
            if snapshot[0] or snapshot[2]:
                log.info("Call capture: found=%s strings=%s hints=%s", *snapshot)
        if new.ringing != self.presence.ringing or new.caller != self.presence.caller:
            log.info("Ringing: %s%s", "yes" if new.ringing else "no", f" ({new.caller})" if new.caller else "")

        now = time.monotonic()
        if new.signed_in is not None:
            self.last_found = now
        elif kind != "sign-in" and now < self.hold_until and self.presence.signed_in is not None:
            new = self.presence     # reloading: keep the last status (a sign-in page always comes through)
        if new.status != self.presence.status:
            self.status_since = now
        if new != self.presence:
            log.info("Status: %s (%s)", new.status, new.availability)
        self.presence = new
        self.updated = time.time()
        self.bridge.publish(new)

        # Never reload under someone signing in.
        if kind == "sign-in":
            return
        if kind == "teams" and now - self.last_found > STUCK_SECONDS and now - self.last_reload > STUCK_SECONDS:
            log.warning("No status for %d minutes; reloading Teams", STUCK_SECONDS // 60)
            self._reloading(now)
            await self.cdp.reload()
        elif kind == "other" and now - self.last_reload > STUCK_SECONDS:
            log.info("Browser left Teams; going back to %s", TEAMS_URL)
            self._reloading(now)
            await self.cdp.navigate(TEAMS_URL)
        elif (STALE_BUSY_SECONDS and kind == "teams" and self.presence.in_call
              and now - self.status_since > STALE_BUSY_SECONDS and now - self.last_reload > STALE_BUSY_SECONDS):
            log.info("'%s' for %d minutes; reloading Teams to check it",
                     self.presence.status, int(now - self.status_since) // 60)
            self._reloading(now)
            self.last_found = now
            await self.cdp.reload()
        elif RELOAD_HOURS and kind == "teams" and now - self.last_reload > RELOAD_HOURS * 3600:
            log.info("Scheduled reload of Teams")
            self._reloading(now)
            self.last_found = now
            await self.cdp.reload()

    def _reloading(self, now: float) -> None:
        self.last_reload = now
        self.hold_until = now + HOLD_SECONDS

    async def run(self) -> None:
        failures = 0
        while True:
            try:
                await self._read_once()
                failures = 0
            except Exception as err:  # keep reading whatever happens
                failures += 1
                if failures in (1, 10) or failures % 60 == 0:
                    log.warning("Could not read the browser (%s): %s", type(err).__name__, err)
                if failures >= 3 and self.presence != UNKNOWN:
                    self.presence = UNKNOWN
                    self.bridge.publish(UNKNOWN)
            await asyncio.sleep(POLL_SECONDS)


async def main() -> None:
    bridge = MqttBridge(
        os.environ.get("MQTT_HOST", "core-mosquitto"),
        int(os.environ.get("MQTT_PORT", "1883")),
        os.environ.get("MQTT_USER", ""),
        os.environ.get("MQTT_PASS", ""),
    )
    supervisor = Supervisor()
    reader = Reader(bridge)

    runner = web.AppRunner(make_app(reader.status))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", 8099).start()
    log.info("Sidebar page on port 8099")

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    tasks = [asyncio.create_task(supervisor.run()), asyncio.create_task(reader.run())]
    await stop.wait()
    log.info("Stopping")
    for task in tasks:
        task.cancel()
    supervisor.stop()
    bridge.stop()
    await reader.cdp.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
