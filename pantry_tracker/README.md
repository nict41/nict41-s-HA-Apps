# Pantry Tracker

![Pantry Tracker logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/pantry_tracker/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Keep track of the food you have and when it needs using. Scan a barcode with your phone, take a photo of the use-by date, and get a reminder before anything goes off.

![The Pantry tab, with an Eat first list and items grouped by how soon they expire](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/pantry_tracker/docs/pantry.webp)

## Features

- Live barcode scanning, with product details from [Open Food Facts](https://world.openfoodfacts.org)
- Reads use-by dates from a photo, on the phone and with a vision model you host yourself
- An Eat first list, search, and filters for fridge, cupboard and freezer
- Mark items eaten, binned, frozen or defrosted
- A daily summary notification with action buttons
- Home Assistant sensors for the whole pantry and for each item

> [!NOTE]
> Live scanning needs Home Assistant over `https://`. Without it you can still take photos. Reading dates from photos needs an OpenAI-compatible vision endpoint, such as Open WebUI or Ollama; you can always type dates in.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
