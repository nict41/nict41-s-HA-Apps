# YouTube Music Sync

![YouTube Music Sync logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/youtube_music_sync/logo.png)

Mirrors public YouTube playlists into a music folder, skipping tracks the
library already has.

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [Per-playlist genre and folder](#per-playlist-genre-and-folder)
- [How duplicates are found](#how-duplicates-are-found)
- [What happens in a cycle](#what-happens-in-a-cycle)
- [When a download fails](#when-a-download-fails)
- [Entities](#entities)
- [Troubleshooting](#troubleshooting)
- [Limits](#limits)
- [Backups and removal](#backups-and-removal)
- [Installation](#installation)

## Requirements

- A music folder Home Assistant can write to, on a network share or in its own `media` or
  `share` folder.
- Public or unlisted playlists. Private ones aren't supported.
- For the sensors, an MQTT broker such as the Mosquitto broker app. Downloads work without
  one.

> [!IMPORTANT]
> YouTube's Terms of Service don't allow downloading, and copying commercial music
> infringes copyright in most countries. Use this for your own uploads, Creative Commons
> material and anything else you have the right to copy.

## Setup

### 1. Point `music_dir` at the right folder

The app can only write below `/media` or `/share`, which is where Home
Assistant surfaces network storage:

- A mount added under **Settings > System > Storage** with usage **Media**
  appears as `/media/<mount name>`.
- One added with usage **Share** appears as `/share/<mount name>`.

So a NAS share called `nas1` holding a `Music` folder is
`/media/nas1/Music`. If a path is wrong, the app says so in the log and
downloads nothing rather than writing into the container (where files would be
lost on the next update).

### 2. Add playlist URLs

```yaml
playlists:
  - https://www.youtube.com/playlist?list=PLxxxxxxxxxxxxxxxx
  - https://www.youtube.com/playlist?list=PLyyyyyyyyyyyyyyyy
```

Public or unlisted playlists. The same track on two of them is downloaded once.

### 3. Run the first cycle as a dry run

`dry_run` is **true** out of the box. Start the app, watch the log, and
check the decisions:

```text
Library indexed: 2431 audio files (2431 read fresh, 0 stale entries dropped) in 48.2s.
Reading playlist https://www.youtube.com/playlist?list=PLxxxxxxxxxxxxxxxx
Playlist 'Driving': 180 available entries.
DRY RUN - nothing was downloaded. 12 track(s) would be fetched, 167 already in the library, 1 filtered by duration.
  would download: Some Band - Song Name (Live)
```

At most `max_downloads_per_cycle` tracks are listed. To see why each of the others was
skipped, and which file it matched, set `log_level` to `debug`.

If tracks you own are shown as "would download", loosen matching
(`title_similarity` down, `duration_tolerance_seconds` up). If tracks you don't
own are being treated as owned, tighten it. Then set `dry_run: false`.

The first scan is the slow one; afterwards only changed files are re-read.

## Options

### Core

| Option | Default | Description |
| --- | --- | --- |
| `playlists` | `[]` | Public playlist URLs to monitor. |
| `music_dir` | `/media/nas1/Music` | Where tracks are written. Must be under `/media` or `/share`. |
| `poll_interval_minutes` | `60` | How often to re-check every playlist (5-1440). |
| `dry_run` | `true` | Report what would happen, write nothing. |

### Audio

| Option | Default | Description |
| --- | --- | --- |
| `audio_format` | `best` | `best` keeps YouTube's own stream (Opus/AAC) with no re-encode. `m4a`, `opus`, `mp3`, `flac`, `vorbis` force a container or codec; `mp3` means a lossy-to-lossy transcode. |
| `output_template` | `%(title)s.%(ext)s` | yt-dlp output template. Match whatever naming the rest of the library uses. |
| `sponsorblock_remove_offtopic` | `true` | Trims non-music intro/outro segments from music videos using SponsorBlock's `music_offtopic` category. |
| `embed_thumbnail` | `true` | Embed the video thumbnail as cover art. |
| `crop_thumbnail_square` | `true` | Centre-crop that art to a square first (YouTube art is 16:9). |

### Duplicate detection

| Option | Default | Description |
| --- | --- | --- |
| `duration_tolerance_seconds` | `5` | How far two durations may differ and still count as the same recording (0-120). |
| `title_similarity` | `0.87` | Title match required before duration is even considered (0.5-1.0). `1.0` demands an exact normalised match. |
| `on_duplicate` | `quarantine` | What to do with a track only revealed as a duplicate *after* downloading: `quarantine` moves it to `.yt_duplicates/` inside `music_dir`, `delete` removes it, `keep` leaves it in place. |

Pre-download duplicates are always skipped without downloading, whatever this
is set to.

### Filtering and pacing

| Option | Default | Description |
| --- | --- | --- |
| `min_duration_seconds` | `60` | Skip anything shorter - shorts, stings, trailers. `0` disables. |
| `max_duration_seconds` | `0` | Skip anything longer - hour-long mixes, full albums. `0` disables. |
| `max_downloads_per_cycle` | `20` | Cap per cycle; the rest waits for the next one. |
| `recheck_unavailable_days` | `30` | The longest wait before a failed track is tried again (0-365). `0` never tries a failed track again, whatever the reason. See [When a download fails](#when-a-download-fails). |
| `download_timeout_minutes` | `120` | Longest time one track may take in total: fetch, SponsorBlock trim, audio extract and thumbnail embed. |
| `progress_interval_seconds` | `30` | How often to log progress for a track in flight. `0` is off. |
| `sleep_between_downloads` | `5` | Seconds between downloads. Raise it if YouTube starts challenging requests. |
| `rate_limit` | `""` | Bandwidth cap, e.g. `1M`. Empty is unlimited. |

### Reliability

| Option | Default | Description |
| --- | --- | --- |
| `cookies_file` | `""` | Path to an exported `cookies.txt`. A bare filename is read from `/addon_configs/<id>_youtube_music_sync/`. Needed if YouTube starts asking to confirm you're not a bot. |
| `use_aria2c` | `false` | Use aria2c as the downloader - multi-connection, more robust on flaky fragments. |
| `auto_update_ytdlp` | `true` | Update yt-dlp on every start. Leave on: YouTube changes extraction every few weeks. |
| `playlist_settings` | `[]` | Per-playlist `genre` and/or `folder` (see below). |
| `extra_args` | `""` | Extra yt-dlp flags, appended last so they override anything above. |
| `log_level` | `info` | `debug` logs every yt-dlp command line. |

## Per-playlist genre and folder

`playlist_settings` lets each playlist set the genre written to its
downloads, and where they are saved:

```yaml
playlist_settings:
  - playlist: "My Dub Playlist"      # title, list= id or full URL
    genre: Dub
  - playlist: PLxxxxxxxxxxxxxxxx
    genre: Spoken Word
    folder: /media/nas1/Podcasts/My Podcast
```

Every `folder` listed here is scanned for duplicates alongside `music_dir`,
so moving a playlist's existing files into its folder never causes them to
be downloaded again. A track on two playlists takes the settings of the
first playlist it was found on.

## How duplicates are found

A track counts as already owned only when its title **and** its length match a file you
have.

- **Titles** are tidied first: "Official Video", "[HD]", track numbers, accents and
  similar extras are ignored. Both the file name and its tags are compared, so it doesn't
  matter whether your files are named `Artist - Title` or only `Title`.
- **Versions are kept apart.** Words such as "Live", "Remix", "Acoustic" and "Extended Mix"
  must match too, so a remix never counts as a copy of the original.

| Result | Meaning | What happens |
| --- | --- | --- |
| New | Nothing similar in the library | Downloaded |
| Duplicate | Title and length match | Skipped |
| Different version | Title matches, but the length or version doesn't | Downloaded, and the log names the similar file |
| Unclear | Title matches, but a length is missing | Downloaded, then checked again |

Every file is checked again after it is downloaded, when its real length is known.
`on_duplicate` decides what happens to a duplicate found at that point.

Each download also carries its YouTube ID in its tags, so the app recognises it even if you
rename it.

## What happens in a cycle

1. The music folder is scanned. Only new and changed files are read again.
2. Each playlist is listed, which downloads nothing.
3. Each track is compared with your library.
4. Missing tracks are downloaded into the app's own storage, then the finished file is moved
   into your music folder. An existing file is never overwritten.

yt-dlp, the program that does the downloading, updates itself each time the app starts,
because YouTube changes often enough to break older versions.

## When a download fails

A failed track waits longer after each failure:

| Reason | Waits |
| --- | --- |
| YouTube says it's unavailable: private, removed, members-only, blocked in your country or age-restricted | 6 hours, 1 day, 3 days, 1 week, 30 days |
| Anything else, such as a network error | 1 hour, 6 hours, 1 day |

After that it is tried every `recheck_unavailable_days`, which also caps every wait above.
A private video can become public again, and an age-restricted one works once `cookies_file`
is set.

If YouTube asks for proof that you're not a bot, the whole app stops for 6 hours. The pause
doubles each time it happens again, up to a day.

## Entities

Published via MQTT discovery under a device named **YouTube Music Sync**:

| Entity | Shows |
| --- | --- |
| `sensor.youtube_music_sync_tracks_downloaded` | Running total. Its attributes have the last 10 titles, why tracks were skipped and the last cycle's counts |
| `sensor.youtube_music_sync_duplicates_skipped` | Running total of skipped entries |
| `sensor.youtube_music_sync_library_tracks` | Files found in the library at the last scan |
| `sensor.youtube_music_sync_last_run` | Timestamp of the last completed cycle |
| `sensor.youtube_music_sync_status` | `idle`, `scanning`, `comparing`, `downloading`, `error`, `misconfigured` |
| `binary_sensor.youtube_music_sync_problem` | On when the last cycle had failures or a playlist couldn't be read |

A notification automation, for example:

```yaml
alias: Notify on new music
triggers:
  - trigger: state
    entity_id: sensor.youtube_music_sync_tracks_downloaded
conditions:
  - "{{ trigger.to_state.state | int(0) > trigger.from_state.state | int(0) }}"
actions:
  - action: notify.mobile_app_your_phone
    data:
      message: >-
        {{ state_attr('sensor.youtube_music_sync_tracks_downloaded',
           'recent_downloads') | first }} saved to the library.
```

## Troubleshooting

**"music_dir ... is not there."**
The mount isn't present. Check **Settings > System > Storage**; the app sees
media mounts as `/media/<name>` and share mounts as `/share/<name>`. Nothing is
downloaded until the path exists - deliberately, so a dropped NAS doesn't cause
a re-download of the whole playlist into the container.

**"No audio files found under ..."**
The scan found nothing, so every entry will look new. Almost always the wrong
`music_dir`.

**"Sign in to confirm you're not a bot"**
YouTube is limiting your address. The app pauses all downloads for 6 hours, then for longer
if it happens again. To make it less likely, export a `cookies.txt` from a browser signed in
to YouTube, put it in the app's config folder (`/addon_configs/<id>_youtube_music_sync/`)
and set `cookies_file: cookies.txt`. A higher `sleep_between_downloads` and a `rate_limit`
also help.

> [!CAUTION]
> `cookies.txt` signs in to your Google account. Consider a separate account for it.

**Tracks downloaded that are already owned**
Check the log line for the verdict. Common causes: the library file has no
readable tags *and* a filename that doesn't resemble the YouTube title, or
SponsorBlock trimmed enough to push the duration outside tolerance. Raise
`duration_tolerance_seconds`, or lower `title_similarity` a little.

**Tracks skipped that you actually wanted**
Raise `title_similarity` toward `1.0` so only near-exact titles count as owned.
With `log_level: debug`, the log names the file each skipped track matched.

**"a file of that name already exists in the library"**
`--no-overwrites` stopped a download from clobbering an existing file of the
same name, but the matcher hadn't called it a duplicate. Usually a genuinely
different track that normalises to the same filename under
`output_template` - give the template more fields, e.g.
`%(title)s [%(id)s].%(ext)s`.

**Settings look like they did not stick**
Every start logs the configuration in force, as an `Options:` line from
the startup script and a `Library: ... | dry_run: ... | aria2c: ...` line from
the app, followed by each playlist URL. Compare those against the
Configuration tab. If they disagree, the options were not read - which the
app refuses to start on, rather than running with its own defaults.

**A track isn't tried again**
It failed earlier and is waiting for its next try. See
[When a download fails](#when-a-download-fails).

**A long track looks like it has hung**
A download in progress logs its progress every
`progress_interval_seconds`:

```text
Downloading 7/60: Augustus Pablo - THE HEAVIEST DUBS
  Augustus Pablo - THE HEAVIEST DUBS: 42.0% of 341.90MiB at 2.11MiB/s ETA 02:15
```

If the percentage is climbing it is working, however long it takes. If it
stops climbing, the transfer has stalled rather than the app.

Note that the timeout covers the *whole* job, not just the transfer. A long
mix spends most of its time in ffmpeg - extracting audio, trimming
SponsorBlock segments, embedding artwork - with no network activity at all. If a very long track still times out, raise
`download_timeout_minutes`.

**Starting over**
Uninstall the app and install it again. That clears its download history and
its record of your library. Files already in the library are untouched
and will simply be re-recognised on the next scan.

## Limits

- Nothing is deleted when a video leaves a playlist or becomes private. Your copy stays.
- SponsorBlock trimming changes a track's length. If `duration_tolerance_seconds` is too
  low, tracks may be downloaded twice; if it's too high, a different edit may be skipped.

## Backups and removal

The app's backups hold its options, download history and `cookies.txt`, but not your
music. Uninstalling the app deletes the history and leaves the music where it is. Its MQTT
entities stay, as unavailable; delete the **YouTube Music Sync** device under **Settings →
Devices & services → MQTT**.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **YouTube Music Sync** from the app store.
