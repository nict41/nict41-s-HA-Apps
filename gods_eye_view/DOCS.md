# God's Eye View

![God's Eye View logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/gods_eye_view/logo.png)

A real-time 3D globe in the Home Assistant sidebar, with live aircraft, ships, satellites,
earthquakes, wildfires, traffic and public cameras. You can ride along with anything you
track in a cockpit view, and control it by voice.

This app packages [bilawalsidhu/gods-eye-view](https://github.com/bilawalsidhu/gods-eye-view)
(MIT). The features, data sources and their limits are upstream's.

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [Direct access and login](#direct-access-and-login)
- [Protecting your keys](#protecting-your-keys)
- [Storage and backups](#storage-and-backups)
- [Troubleshooting](#troubleshooting)
- [About the project](#about-the-project)
- [Installation](#installation)

## Requirements

- An `amd64` or `aarch64` Home Assistant host with about 500 MB of free disk space for the
  image, and a few hundred MB of free memory.
- A device with a reasonable graphics chip to view it on. Your **browser** draws the globe,
  not Home Assistant.
- Internet access for the maps and live data.

## Setup

1. Start the app and open **God's Eye View** in the sidebar. The globe usually appears
   within 30 seconds.
2. It works without any keys: you get aircraft, satellites, earthquakes, public cameras,
   bike-share, terrain and radio.
3. To add more, set the keys you want in [Options](#options) and restart the app.

> [!IMPORTANT]
> The app also listens on port `8037`, with no login until you set one. Either
> [add a login](#direct-access-and-login), or clear the port under **Configuration →
> Network** if you only use the sidebar.

## Options

Every option is optional. Restart the app after changing one.

### Data sources

| Option | Adds | Get it from |
|---|---|---|
| `cesium_ion_token` | Photorealistic 3D cities and detailed terrain | [Cesium ion](https://ion.cesium.com/tokens), free for personal use |
| `google_maps_api_key` | Direct 3D tiles and place search | [Google Maps Platform](https://developers.google.com/maps/documentation/tile/get-api-key), **charged by use** |
| `google_maps_server_api_key` | A second Google key for calls the app makes itself. See [Protecting your keys](#protecting-your-keys) | As above |
| `mapillary_client_token` | Street-level photos | [Mapillary](https://www.mapillary.com/dashboard/developers), free |
| `openai_api_key` | Voice control and AI descriptions | [OpenAI](https://platform.openai.com/api-keys), **charged by use** |
| `aisstream_api_key` | Live ships worldwide | [AISStream](https://aisstream.io), free |
| `firms_map_key` | Active fires | [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/api/map_key/), free |
| `tomtom_api_key` | Live traffic | [TomTom](https://developer.tomtom.com), with a free allowance |
| `ll2_api_token` | More frequent rocket launch updates | [Launch Library 2](https://thespacedevs.com) |
| `opensky_client_id` and `opensky_client_secret` | More frequent aircraft updates. Set both. | [OpenSky](https://opensky-network.org), free |

### App settings

| Option | Default | Description |
|---|---|---|
| `auth_username` and `auth_password` | _(blank)_ | Login for port `8037`. Set both. |
| `auth_session_days` | `7` | How many days a login lasts (1-365). |
| `client_diagnostics` | `true` | Report loading problems from your browser in the app's log. |
| `extra_env` | _(none)_ | More of upstream's settings, as `NAME=value`. See below. |

### More settings with `extra_env`

Upstream has about thirty more settings, listed in its
[`.env.example`](https://github.com/bilawalsidhu/gods-eye-view/blob/main/.env.example).
Add any of them like this:

```yaml
extra_env:
  - OPENAI_REALTIME_VOICE=marin
  - TOMTOM_DAILY_TILE_BUDGET=2000
  - CCTV_MAX_SOURCES=400
```

These are useful for controlling cost:

| Variable | Default | What it limits |
|---|---|---|
| `GEV_RATELIMIT_OPENAI_PER_MIN` | `30` | OpenAI requests per minute from each viewer. `0` removes the limit. |
| `GEV_RATELIMIT_GOOGLE_PER_MIN` | `120` | Google Places requests per minute from each viewer. `0` removes the limit. |
| `TOMTOM_DAILY_TILE_BUDGET` | `6000` | Traffic tiles a day, to stay within TomTom's free allowance. |

Each group of public cameras also has `CCTV_*_ENABLED` and `CCTV_*_MAX_SOURCES` settings.

### The "POWER UP" panel

The globe has its own panel for keys. It is read-only here, and shows your keys as
*externally managed*. Set them on the app's **Configuration** tab instead, so that nobody
who opens the page can change them.

## Direct access and login

The sidebar is protected by your Home Assistant login. The app is also at
`http://<Home Assistant address>:8037`, which is open to anyone who can reach it until you
set `auth_username` and `auth_password`.

- Sessions last `auth_session_days`. Changing the username or password signs everyone out.
- After five wrong attempts from one address, it has to wait: a minute at first, and up to
  15 minutes. Behind a tunnel or reverse proxy, everyone who comes through it counts as one
  address, so wrong guesses by a stranger can make you wait too.
- The sidebar never asks for this login.

To use it away from home, put a tunnel or a reverse proxy with HTTPS in front of port
`8037`, and set the login first. With Cloudflare, a Cloudflare Access policy is stronger,
because strangers never reach your machine at all. Use both if you can.

## Protecting your keys

Some keys are part of the page, because your browser uses them itself:
`google_maps_api_key`, `cesium_ion_token` and `mapillary_client_token`. Anyone who can open
the page can copy them, even with a login. All the other keys stay in the app.

For a Google key, which can cost you money:

1. In Google Cloud, **restrict the key** to the addresses you open the app from, as HTTP
   referrers. It is then no use elsewhere.
2. **Set a quota** for each API under **APIs & Services → Quotas**, so requests stop at
   the limit instead of adding to your bill.
3. Put a second key, restricted to your home's IP address, in
   `google_maps_server_api_key`. The app uses it for place search and Street View, so the
   first key only needs access to map tiles and geocoding.

## Storage and backups

Everything is in the app's `/data` folder:

| Path | Contents |
|---|---|
| `/data/.env` | Keys saved from inside the globe by older versions. An app option takes priority. |
| `/data/cache` | Downloaded satellite, fire, traffic and terrain data |
| `/data/logs` | Voice control logs |
| `/data/session.key` | Signs login sessions |

All of it, and the options with your keys, is in the app's backups, so keep those private.
Uninstalling the app deletes it.

## Troubleshooting

**The globe stays on "Initializing systems…".** Your browser reports its progress in the
app's log. Look for the `[client]` lines:

```text
[client] 1.7s  phase: Initializing systems...
[client] 14.5s console.warn: [MapStack] Esri World Imagery unavailable, falling back to OSM
[client] 20.2s stalled: still on "Initializing systems..." after 20.2s; 13 request(s) open: GET https://tile.openstreetmap.org/...
[client] 28.6s ready: globe ready after 28.6s
```

| Line | Meaning |
|---|---|
| `phase:` | The step it has reached. The last one shown is where it stopped. |
| `stalled:` | Repeats every 20 seconds while it waits, and lists the requests still open. |
| `pending:`, `xhr-failed:`, `fetch-failed:` | A request that never finished. The address shows which service is the problem. |
| `suppressed:` | More of the same messages from one address. |
| `ready:` | The globe has loaded, and how long it took. |

A blocked map service isn't enough to stop it: the app tries the next one after about 12
seconds, and ends with plain terrain.

The log also shows whether the app itself can reach the internet:

```text
Reachability: Esri basemap OK (HTTP 200)
Reachability: CelesTrak FAILED — no response within 8s
```

**The sidebar panel is blank and the log says it couldn't read the ingress path.** Restart
the app. If that doesn't help, reinstall it. Port `8037` still works meanwhile.

**Aircraft stop updating.** OpenSky limits requests without an account. Add
`opensky_client_id` and `opensky_client_secret`.

**Voice control does nothing.** It needs `openai_api_key` and permission to use the
microphone. Browsers only allow the microphone on `https://` pages, so open Home Assistant
over HTTPS and use the sidebar.

## About the project

Upstream describes this as a client for exploring and learning, not a hardened service. It
uses only public feeds, and its author rules out features for searching for named people,
recognising faces or tracking individuals.

[DEVELOPMENT.md](https://github.com/nict41/nict41-s-HA-Apps/blob/main/gods_eye_view/DEVELOPMENT.md)
explains how the sidebar and direct access share one server, for anyone changing the app.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add
this repository to Home Assistant, then install **God's Eye View** from the app
store.
