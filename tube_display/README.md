# Tube Display

![Tube Display logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/tube_display/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Shows Home Assistant information on an IPSTube clock: six small colour screens in a row.
Design screens in the browser, and the app draws them and sends them to the clock.

![An IPSTube clock showing a Claude usage dashboard made with Tube Display](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/tube_display/docs/clock-claude.webp)

## Features

- A visual editor in the sidebar, with a live preview, ready-made screens and a setup wizard
- Gauges, graphs, weather, clocks, progress bars, tickers, camera pictures, GIFs and your
  own pictures, or a free design across all six tubes
- Values change on the clock as soon as they change in Home Assistant
- Actions for automations: show a screen, flash a message, pause, or go to the next screen
- Night brightness that follows the sun, quiet hours, and support for several clocks
- Offers new clock firmware as a normal Home Assistant update

![The screen editor](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/tube_display/docs/editor-desktop.webp)

## Requirements

- An IPSTube clock running [HA Tubes](https://github.com/nict41/HA-Tubes) 2.3.0 or later.
  The firmware it came with can't show pictures sent to it. Version 2.6 or later is best:
  GIFs need 2.4, smooth transitions 2.5 and the flip transition 2.6.
- An MQTT broker, such as the Mosquitto broker app.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md). [DEVELOPMENT.md](DEVELOPMENT.md) covers how it works inside.

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
