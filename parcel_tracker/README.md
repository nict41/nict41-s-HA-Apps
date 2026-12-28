# Parcel Tracker

![Parcel Tracker logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/parcel_tracker/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Finds tracking numbers in your shipping emails and shows every parcel's progress on one dashboard, so there are no tracking numbers to copy and paste.

![The dashboard, with one parcel to confirm and three in transit, each with a progress bar](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/parcel_tracker/docs/dashboard.webp)

## Features

- Checks one or more mailboxes over IMAP, read-only: nothing is marked as read, moved or deleted
- Recognises AliExpress, eBay, Amazon and Cainiao emails, and numbers from UPS, FedEx, DHL, Royal Mail, DPD, Evri and other carriers
- Holds uncertain matches for you to confirm
- Live status through [17track](https://www.17track.net/) or [Track123](https://www.track123.com/)
- A Home Assistant sensor for each parcel, and a Lovelace card

> [!NOTE]
> Live status needs an API key from 17track or Track123. Without one, parcels are still found and listed, with a link to track each one online.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
