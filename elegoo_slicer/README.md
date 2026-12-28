# ElegooSlicer

![ElegooSlicer logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/elegoo_slicer/logo.png)

![Supports amd64 Architecture][amd64-shield]

[ElegooSlicer](https://github.com/ELEGOO-3D/ElegooSlicer), Elegoo's fork of OrcaSlicer, running as a desktop in your browser. Slice models and send jobs to your printers from the Home Assistant sidebar, with nothing installed on the computer you're using.

## Features

- The full slicer desktop in the sidebar, behind your Home Assistant login
- Sends jobs to printers on your network
- Opens models from, and saves G-code to, `/share` and `/media`, including network storage
- A slice API, so automations and other apps can slice with your saved presets
- Optional direct access on its own port, with a password

> [!NOTE]
> The image is large and runs a full desktop session. If you only slice now and then, turn off **Start on boot** and start it when you need it. Printers aren't discovered automatically, so add them by IP address.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
