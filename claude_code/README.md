# Claude Code (HA Server)

![Claude Code (HA Server) logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/claude_code/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

[Claude Code](https://docs.anthropic.com/en/docs/claude-code) in a terminal in your Home Assistant sidebar, and as a device in the Claude app, so you can start new sessions on your Home Assistant machine from your phone.

## Features

- A web terminal with Claude Code, working in your Home Assistant configuration folder
- A Home Assistant MCP server, so Claude can read entities and call services
- A safety guard that blocks or asks before actions that could take Home Assistant offline
- A **Remote Control server**: the machine appears as **HA Server** in the Claude mobile app and on claude.ai/code, and can run several sessions at once without the panel open

> [!WARNING]
> Claude can read and change your configuration and call services, and anyone who can sign in to your Home Assistant can open the terminal. Read [What Claude can reach](DOCS.md#what-claude-can-reach) before you install it.

> [!IMPORTANT]
> Don't run this and the original Claude Code app at the same time: they share `/homeassistant/.claudecode`. [Moving from the original app](DOCS.md#moving-from-the-original-app) explains how to switch.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

## Based on hass-claude

This is version 1.2.84 (commit `8126557`) of the Claude Code app from [sproft/hass-claude](https://github.com/sproft/hass-claude), by Robson Felix and that project's contributors, under the MIT licence (kept in [LICENSE](LICENSE)). Nearly all of the app is their work: the image, the web terminal, the MCP setup, the privileged-action guard and most of the user guide.

The original starts Claude only when someone opens the panel, and Remote Control there shares that one conversation. This copy adds Claude Code's server mode, which registers the machine itself and starts with the app.

| Change | Details |
|---|---|
| **Remote Control server** | Runs `claude remote-control` in a detached tmux session from boot, and restarts it with a back-off if it exits. It waits for a Claude login, and for a running Claude Code update. `bypassPermissions` is never passed to it. See [`ha-server-remote-control.sh`](rootfs/usr/local/bin/ha-server-remote-control.sh). |
| **Device name** | A small `LD_PRELOAD` library, loaded into the Remote Control server only, reports the name you choose instead of the container's hostname. Sessions still see the real one. See [`hostname_override.c`](rootfs/usr/src/ha-server/hostname_override.c). |
| **Clean stop** | The app stops the Remote Control server first and waits up to 45 seconds, so its sessions reconnect after a restart. |
| **One-time data import** | Moves the private `/data` folder from the original app. See [`ha-server-import-data.sh`](rootfs/usr/local/bin/ha-server-import-data.sh). |
| **Terminal access** | The web terminal answers only Home Assistant's ingress proxy, so other apps can't open it. |
| **Your MCP servers are kept** | The original deletes any MCP server named `playwright` each time it starts. This copy doesn't. |
| **Base image** | Alpine 3.23, with the distribution's security updates applied at build time. |
| **Tests** | A [test suite](app) for the scripts, options and startup command. |

[CHANGELOG.md](CHANGELOG.md) has the details. Moving to a newer upstream version means applying these changes again.

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
