# YouTube Music Sync

![YouTube Music Sync logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/youtube_music_sync/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Watches public YouTube playlists and saves their audio to your music folder, skipping tracks your library already has.

## Features

- Compares both title and length, so a song saved under another name isn't downloaded twice, and a live version or remix isn't mistaken for the original
- Keeps YouTube's own audio by default, with no loss from converting it
- Adds tags and square cover art, and trims talking from music videos
- Never overwrites a file, and sets aside doubtful duplicates instead of deleting them
- Sensors for downloads, skipped tracks, status and problems (needs an MQTT broker)

The first run is a dry run: it lists what it would download and writes nothing.

> [!IMPORTANT]
> YouTube's Terms of Service don't allow downloading, and copying commercial music infringes copyright in most countries. Use this for your own uploads, Creative Commons material and anything else you have the right to copy.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
