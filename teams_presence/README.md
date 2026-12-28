# Teams Presence

![Teams Presence logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/teams_presence/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Your Microsoft Teams status in Home Assistant, with no Azure app registration and nothing installed on your work PC.

The app keeps Teams web open in its own browser. You sign in once from the app's page, and it reads your status from there.

## Features

- Your status (Available, Busy, In a call, Do not disturb, Away and more), with an out-of-office attribute
- Binary sensors for being in a call, for an incoming call (with the caller, when Teams shows it) and for being signed in
- Entities appear by themselves through MQTT discovery
- Only reads the page: it never clicks, types or answers anything

> [!NOTE]
> Needs an MQTT broker, and a work account that can sign in to Teams web from a personal device. Try that in a browser first.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
