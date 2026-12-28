# Kiwix

![Kiwix logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/kiwix/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Browse, download and read offline copies of Wikipedia and other sites, stored on your NAS rather than on Home Assistant's own disk. It combines [kiwix-serve](https://wiki.kiwix.org/wiki/Kiwix-serve) with a library manager in one sidebar panel.

![The Browse & download tab, listing Wikipedia editions with their sizes and download buttons](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/kiwix/docs/browse.webp)

## Features

- Search the whole Kiwix catalogue and download with one click
- Downloads resume after an interruption, an app update or a restart
- Refuses a download that won't fit in the space left on the share
- Choose which archives are served, and read them inside Home Assistant
- Optional read-only access for other devices on your network

> [!NOTE]
> Archives can be very large: the complete English Wikipedia with images is over 100 GB. Smaller editions without pictures are available. You need network storage set up in Home Assistant first.

## Running without Home Assistant

A standalone Docker version with the same features is in [docker/](docker/README.md).

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
