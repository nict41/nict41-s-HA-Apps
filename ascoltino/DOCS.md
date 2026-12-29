# Transcribe-a-bot

![Transcribe-a-bot logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/ascoltino/logo.png)

A Telegram bot that turns voice notes and audio files into text. The transcription runs
on your own Home Assistant machine.

```text
You --- voice note ---> Telegram ---> this app
                                        |  downloads the audio
                                        |  transcribes it on this machine
You <-- transcript ---- Telegram <------+
```

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [What it transcribes](#what-it-transcribes)
- [Choosing a model](#choosing-a-model)
- [Options](#options)
- [Troubleshooting](#troubleshooting)
- [Privacy and security](#privacy-and-security)
- [What this app changes](#what-this-app-changes)
- [Backups and removal](#backups-and-removal)
- [Installation](#installation)

## Requirements

- An `amd64` or `aarch64` Home Assistant host.
- A Telegram account.
- Internet access to Telegram, and to Hugging Face to download the model. The app needs
  no open port, webhook or tunnel.
- Free disk space for the model: about 600 MB for Parakeet, and up to about 3 GB for the
  largest Whisper sizes.

## Setup

1. In Telegram, message [@BotFather](https://t.me/BotFather), send `/newbot` and copy the
   token it gives you.
2. Message [@userinfobot](https://t.me/userinfobot) to get your numeric chat ID.
3. On the app's **Configuration** tab, set:
   - `bot_token` to the token
   - `allowed_chat_ids` to your chat ID
   - `admin_chat_id` to your chat ID as well, if you want alerts about other people
     trying the bot
4. Start the app. The first start downloads the model, so give it a few minutes. The log
   shows `✅ Ready!` when it is done.
5. Send or forward a voice note to your bot. The transcript arrives as a reply.

## What it transcribes

| You send | Telegram calls it |
|---|---|
| A voice note, recorded in Telegram or forwarded | `voice` |
| An audio file such as mp3, m4a or ogg | `audio` |
| A round video message | `video_note` |
| An audio file sent as a document | `document` with an `audio/*` type |

Voice notes from other apps, such as WhatsApp, reach Telegram as `audio` files. Many
transcription bots ignore those; this one accepts them, whether you share them directly
or forward them through a multi-network app such as [Beeper](https://www.beeper.com). They
arrive without "forwarded from" details, so the bot can't say who sent them.

Telegram only lets bots download files up to **20 MB**, which is tens of minutes of
compressed speech.

## Choosing a model

| Model | Speed on a CPU | Languages | Notes |
|---|---|---|---|
| `parakeet-en` (default) | Fast | English | Parakeet-TDT v2. The best choice for English. |
| `parakeet` | Fast | 25 European languages, detected automatically | Parakeet-TDT v3. |
| `tiny`, `base`, `small` | Slower as they get larger | About 100 | Whisper. Less accurate. |
| `turbo` | Slow | About 100 | Whisper large-v3 turbo. |
| `medium`, `large-v2`, `large-v3` | Slowest | About 100 | The most accurate Whisper sizes. |

Set `language` when you use a Whisper model. Changing the model downloads the new one
the next time the app starts.

## Options

| Option | Default | Description |
|---|---|---|
| `bot_token` | _(blank)_ | Token from @BotFather. **Required.** |
| `model` | `parakeet-en` | Speech model. See [Choosing a model](#choosing-a-model). |
| `language` | `en` | Two-letter language code for Whisper. Parakeet ignores it. |
| `beam_size` | `1` | Whisper search width (1-10). Higher can be slightly more accurate and is slower. Parakeet ignores it. |
| `vad_filter` | `false` | Skip silence before transcribing (Whisper only). |
| `threads` | `0` | CPU threads to use (0-16). `0` uses every core; set one fewer than you have if other apps need the CPU. |
| `show_footer` | `true` | Add a line with the time taken and the model under each transcript. |
| `bot_name` | _(blank)_ | Name to show in the footer. |
| `admin_chat_id` | _(blank)_ | Chat that gets one alert for each unknown chat that sends audio. |
| `allowed_chat_ids` | _(blank)_ | Chat IDs that may use the bot, separated by commas. Group IDs are negative. **Blank lets anyone use it.** |

Restart the app after changing an option.

## Troubleshooting

**The bot doesn't reply.**

- Check that your chat ID is in `allowed_chat_ids`. If `admin_chat_id` is set, a blocked
  chat causes an alert there.
- Make sure only **one** copy of the bot runs with this token. Two apps sharing a token,
  including the original Ascoltino app, each receive only some of the messages.
- Check that the app is running. Telegram keeps messages for up to 24 hours and delivers
  them when it starts again.

**"❌ Could not transcribe audio."** The model found no speech, or failed. The log inside
the container has the details.

**"❌ Could not read the audio file."** The file isn't audio the app can decode. Send it
again as a voice note or an mp3.

**The transcript is in the wrong language or inaccurate.** `parakeet-en` only understands
English. Use `parakeet` for other European languages. For anything else, use a Whisper
model such as `small` or `turbo`, and set `language`.

**Transcripts are slow.** Use a Parakeet model or a smaller Whisper size.

**You need more detail than the log shows.** The **Log** tab only shows the start-up
messages. Each message received, transcribed or ignored is recorded in
`/data/logs/bot.log` inside the app's container.

## Privacy and security

- Audio is transcribed on your machine and isn't sent to a transcription service.
  Telegram carries the messages in both directions, as with any bot.
- Set `allowed_chat_ids`. Otherwise anyone who finds the bot can use your CPU.
- Anyone with the bot token controls the bot. If it leaks, send `/revoke` to @BotFather
  and paste in the new token.

## What this app changes

This is [soldatigabriele/ascoltino](https://github.com/soldatigabriele/ascoltino) 1.4.1
with three changes:

- **Audio files work.** The original only reads Telegram's `voice` messages and ignores
  the other three kinds in [the table above](#what-it-transcribes).
- **An English-only model.** `parakeet-en` is offered beside the original's `parakeet`.
- **No start-up message.** The bot doesn't message you each time the app restarts.

The image is built from the original's published image, and
[`patch.py`](https://github.com/nict41/nict41-s-HA-Apps/blob/main/ascoltino/patch.py)
makes these edits during the build. If a new upstream version moves the code they touch,
the build fails instead of producing a half-patched bot.

## Backups and removal

The app's backups hold its options, including the bot token, and its message log.
Downloaded speech models are left out and are fetched again when needed. Uninstalling
the app deletes all of it. The bot itself stays on Telegram until you delete it with
[@BotFather](https://t.me/BotFather).

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **Transcribe-a-bot** from the app store.
