# Android Dev

![Android Dev logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/android_dev/logo.png)

![Supports amd64 Architecture][amd64-shield]

Android builds and phone control for Claude Code and other agents: the Android SDK, Gradle and wireless adb, plus ESP32 firmware builds with PlatformIO, through an authenticated MCP server.

## Features

- Gradle builds as queued background jobs, with artifacts and optional release signing
- Pair and control phones or network emulators over Wi-Fi: install, launch, tap, type, screenshots and logs
- Compact screen reads and multi-step flows, so an agent needs fewer calls and less context
- Runs instrumented tests and returns a short pass/fail summary
- ESP32 firmware builds with PlatformIO, for containers that can't run the toolchain themselves

> [!WARNING]
> The MCP token allows code to run in this app and commands to run on paired phones. Use a long random token and don't publish the port.

> [!NOTE]
> amd64 only. You need to accept Google's Android SDK licence in the options before the SDK is downloaded.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
