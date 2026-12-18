# Changelog

## 0.2.2

- **A stuck "In a call" no longer lasts all day.** Teams web can keep showing a call or meeting after it has ended, for example when the call was on another device. A busy status that hasn't changed for 30 minutes is now checked by reloading the page.
- **The page is reloaded every hour by default** (`reload_hours` was 24), to catch other statuses that go stale. If you set `reload_hours` yourself, your value is kept.
- **No "Unknown" during a reload:** while a reload the app started is loading (up to 90 seconds), the last status is kept, so automations that follow your status don't flicker. A sign-in page still comes through at once.

## 0.2.1

- Caller fix: a call from an unsaved number now shows the number. It used to show a button label such as "More options".

## 0.2.0

- New `binary_sensor.teams_ringing`: on while a Teams call is ringing, with a `caller` attribute when Teams shows the caller's name. It's detected from Teams' in-page incoming-call pop-up (Accept / Decline).
- Call-capture log: whenever the page shows anything call-like, the app logs its labels, so detection can be checked against a real call.
- Default check interval is now 2 seconds, so a ring is caught quickly (existing installs keep their setting).
- The sidebar page shows "Incoming call from …" while ringing.
- Docs: a full "How it works" section (status, out of office, in a call, incoming calls, sign-in, self-healing, MQTT topics) and troubleshooting.

## 0.1.3

- Read the status from the word after "status" in Teams' profile label first. With automatic replies on, Teams shows "status Available, Out of office", which was read as Out of office.
- Out of office is now an attribute (`out_of_office`) on `sensor.teams_presence`, and is shown on the sidebar page.

## 0.1.2

- Fix "400: Bad Request" on the sidebar page: Home Assistant's security filter rejects `../` in a query string. The browser view now connects on noVNC's default path, so the page passes no path at all.

## 0.1.1

- Fix the sidebar's browser view failing with "Failed to connect to server": noVNC 1.6 resolves its connection path relative to its own page, so it was asking for a path that does not exist.
- Log when the browser view opens and closes.

## 0.1.0

- First release: Teams web in a sandboxed Chromium, sign-in through the sidebar (noVNC), status read every few seconds and published over MQTT discovery as `sensor.teams_presence`, `sensor.teams_availability`, `binary_sensor.teams_in_call` and `binary_sensor.teams_signed_in`.
