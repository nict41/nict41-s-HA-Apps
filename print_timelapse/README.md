# 3D Print Timelapse

![3D Print Timelapse logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/print_timelapse/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Records a timelapse of every 3D print and keeps the finished GIFs in a gallery in the Home Assistant sidebar.

![The gallery, with a print being captured at 70% and three finished timelapses](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/print_timelapse/docs/gallery.webp)

## Features

- Works with any printer and camera that Home Assistant can see
- One frame per percent of progress, so every timelapse is a similar length
- A gallery to play, download and manage finished timelapses, and to watch the current one build up
- Optional automatic copy to a NAS share

> [!NOTE]
> Your automations tell the app when a print starts, advances and finishes. The documentation has ready-made examples to copy.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
