"""Reader: reloads a stale busy status, and keeps the last status while a reload loads."""

import asyncio

import main
from presence import Presence


TEAMS = "https://teams.microsoft.com/v2/"


class FakeBridge:
    def __init__(self):
        self.published = []

    def publish(self, presence):
        self.published.append(presence)


class FakeCDP:
    def __init__(self):
        self.page = None
        self.reloads = 0
        self.navigations = []

    async def evaluate(self, expression):
        return self.page

    async def reload(self):
        self.reloads += 1

    async def navigate(self, url):
        self.navigations.append(url)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _page(label):
    return {"url": TEAMS, "labels": [label]}


def _reader(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(main.time, "monotonic", clock)
    monkeypatch.setattr(main, "RELOAD_HOURS", 0)     # only the reloads under test
    reader = main.Reader(FakeBridge())
    reader.cdp = FakeCDP()
    return reader, clock


def _read(reader):
    asyncio.run(reader._read_once())


def test_busy_status_unchanged_for_30_minutes_reloads_once(monkeypatch):
    reader, clock = _reader(monkeypatch)
    reader.cdp.page = _page("Your profile picture with status displayed as In a call")
    _read(reader)
    assert reader.presence.status == "In a call"
    clock.t += 29 * 60
    _read(reader)
    assert reader.cdp.reloads == 0
    clock.t += 2 * 60
    _read(reader)
    assert reader.cdp.reloads == 1
    clock.t += 60                                     # still busy: not again straight away
    _read(reader)
    assert reader.cdp.reloads == 1
    clock.t += 30 * 60
    _read(reader)
    assert reader.cdp.reloads == 2


def test_available_for_hours_does_not_reload(monkeypatch):
    reader, clock = _reader(monkeypatch)
    reader.cdp.page = _page("Your profile picture with status displayed as Available")
    _read(reader)
    clock.t += 5 * 3600
    _read(reader)
    assert reader.cdp.reloads == 0


def test_status_change_restarts_the_busy_timer(monkeypatch):
    reader, clock = _reader(monkeypatch)
    reader.cdp.page = _page("Your profile picture with status displayed as In a meeting")
    _read(reader)
    clock.t += 20 * 60
    reader.cdp.page = _page("Your profile picture with status displayed as In a call")
    _read(reader)
    clock.t += 20 * 60
    _read(reader)
    assert reader.cdp.reloads == 0


def test_last_status_is_kept_while_the_reload_loads(monkeypatch):
    reader, clock = _reader(monkeypatch)
    reader.cdp.page = _page("Your profile picture with status displayed as In a call")
    _read(reader)
    clock.t += 31 * 60
    _read(reader)                                     # triggers the reload
    assert reader.cdp.reloads == 1
    reader.cdp.page = {"url": TEAMS, "labels": []}    # loading: no status yet
    clock.t += 5
    _read(reader)
    assert reader.presence.status == "In a call"
    assert all(p.status != "Unknown" for p in reader.bridge.published)
    reader.cdp.page = _page("Your profile picture with status displayed as Out of office")
    clock.t += 5
    _read(reader)
    assert reader.presence.status != "In a call"


def test_hold_ends_after_90_seconds(monkeypatch):
    reader, clock = _reader(monkeypatch)
    reader.cdp.page = _page("Your profile picture with status displayed as Busy")
    _read(reader)
    reader._reloading(clock.t)
    reader.cdp.page = {"url": TEAMS, "labels": []}
    clock.t += main.HOLD_SECONDS + 1
    _read(reader)
    assert reader.presence.status == "Unknown"


def test_sign_in_page_is_never_held(monkeypatch):
    reader, clock = _reader(monkeypatch)
    reader.cdp.page = _page("Your profile picture with status displayed as Available")
    _read(reader)
    reader._reloading(clock.t)
    reader.cdp.page = {"url": "https://login.microsoftonline.com/common/oauth2", "labels": []}
    clock.t += 5
    _read(reader)
    assert reader.presence.signed_in is False
