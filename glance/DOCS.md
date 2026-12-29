# Glance Dashboard

![Glance logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/glance/logo.png)

[Glance](https://github.com/glanceapp/glance) is a self-hosted dashboard that puts your
feeds in one place: RSS, weather, bookmarks, calendars, Hacker News, stocks, Twitch,
YouTube, Reddit and more. This app runs it in the Home Assistant sidebar.

## Contents

- [Setup](#setup)
- [Editing the dashboard](#editing-the-dashboard)
- [Options](#options)
- [Direct access](#direct-access)
- [Troubleshooting](#troubleshooting)
- [Backups and removal](#backups-and-removal)
- [Installation](#installation)

## Setup

1. Start the app and open **Glance** in the sidebar. It shows a sample dashboard with a
   calendar, New York weather, news feeds, clocks and markets.
2. Open `glance/glance.yml` in your Home Assistant configuration folder. The app creates
   it on first start.
3. Change it to suit you, then restart the app.

| Where you edit from | Path |
|---|---|
| File editor app | `glance/glance.yml` |
| Samba share | `config/glance/glance.yml` |
| Terminal & SSH app | `/config/glance/glance.yml` |

## Editing the dashboard

The [Glance configuration reference](https://github.com/glanceapp/glance/blob/v0.8.8/docs/configuration.md)
lists every widget and its settings. This example has a calendar, the weather, an RSS feed
and a colour theme:

```yaml
pages:
  - name: Home
    columns:
      - size: small
        widgets:
          - type: calendar
          - type: weather
            location: London, United Kingdom
      - size: full
        widgets:
          - type: rss
            title: Home Assistant
            feeds:
              - url: https://www.home-assistant.io/atom.xml

theme:
  background-color: 50 1 6
  primary-color: 24 97 58
```

### Differences from standalone Glance

The app builds the file Glance reads from yours, so a few things in the Glance reference
work differently here:

- **Keep `pages:` first.** The app uses everything from the `pages:` line to the end of
  the file and ignores anything above it. Put `theme:`, `branding:` and other top-level
  settings below your pages.
- **Leave out `server:`.** The app sets the port and base URL itself. A second `server:`
  section stops Glance from starting.
- **Use full paths with `$include`.** For a file beside `glance.yml`, write
  `$include: /config/glance/news.yml`.
- **Environment variables aren't available.** Home Assistant has no way to set them for
  an app, so put values such as API keys directly in the file.
- **Restart the app after each edit.** Glance's automatic reload doesn't see changes to
  your file.

## Options

| Option | Default | Description |
|---|---|---|
| `log_level` | `info` | How much the app writes to its log: `trace`, `debug`, `info`, `warning`, `error` or `fatal`. It covers the app's own messages and its web server. Glance itself has no log level, so its messages always appear. |

## Direct access

The sidebar needs no port. To open Glance at its own address as well, for example on a
wall tablet, give port `8099` a number under **Configuration → Network**, then restart the
app and browse to `http://<your Home Assistant address>:<port>`.

> [!WARNING]
> Direct access has no login, so anyone on your network can see the dashboard. Don't
> forward the port to the internet.

## Troubleshooting

**The app stops after an edit.** The configuration has a mistake. The log names it. YAML
is strict about indentation, so use spaces rather than tabs.

**The sample dashboard is back.** The app couldn't find a line starting with `pages:` in
your file. It must not be indented.

**A theme or other setting has no effect.** Move it below `pages:`. See
[Differences from standalone Glance](#differences-from-standalone-glance).

**A change doesn't show.** Restart the app, then reload the page.

**One widget shows an error.** Glance fetches each widget from the internet itself, so
check that the feed or service works from another device.

## Backups and removal

`glance/glance.yml` is in your Home Assistant configuration folder, so it is part of
Home Assistant's own backups, not the app's. It stays there when you uninstall the
app. Delete the `glance` folder yourself if you no longer want it.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps)
to add this repository to Home Assistant, then install **Glance
Dashboard** from the app store.
