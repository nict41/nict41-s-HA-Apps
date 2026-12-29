# Transcribe-a-bot

![Transcribe-a-bot logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/ascoltino/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

A private Telegram bot that turns voice notes and audio files into text. The transcription runs on your own Home Assistant machine, so no audio goes to a cloud speech service.

## Features

- Send or forward a voice note and get the transcript as a reply
- Accepts audio files too, including voice notes shared from WhatsApp or through [Beeper](https://www.beeper.com)
- NVIDIA Parakeet for English and 24 other European languages, or Whisper for about 100 languages
- An allow list of chats, with an alert when anyone else tries the bot
- Outbound connections only: no open port, webhook or tunnel

> [!IMPORTANT]
> Set `allowed_chat_ids` before you start the app. If it is empty, anyone who finds the bot can use it.

## Documentation

Setup, models, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

## Credits

Built on [soldatigabriele/ascoltino](https://github.com/soldatigabriele/ascoltino) 1.4.1. [What this app changes](DOCS.md#what-this-app-changes) explains the differences.

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
