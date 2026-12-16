# Changelog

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
