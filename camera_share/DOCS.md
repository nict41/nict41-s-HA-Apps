# Camera Share

![Camera Share logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/camera_share/logo.png)

Shares **one** Home Assistant camera as a read-only web page, so you can publish it to
friends, for example through a Cloudflare tunnel, without giving anyone a Home Assistant
login.

It was written for the chamber camera on an Elegoo Centauri Carbon 2, which allows only
**one** connection and whose firmware can crash when something opens a second. However
many people watch the page, Home Assistant sees one viewer.

```text
Home Assistant camera stream   (one subscription, only while someone watches)
   |
   +-> this app                (keeps the latest frame in memory)
         +-> viewer 1
         +-> viewer 2
         +-> ...
```

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [What viewers see](#what-viewers-see)
- [Access and privacy](#access-and-privacy)
- [Web addresses](#web-addresses)
- [How it protects the camera](#how-it-protects-the-camera)
- [Troubleshooting](#troubleshooting)
- [Backups and removal](#backups-and-removal)
- [Installation](#installation)

## Requirements

- A camera entity in Home Assistant.
- To share it outside your home, a tunnel or reverse proxy. This guide uses the
  [Cloudflared app](https://github.com/brenner-tobias/addon-cloudflared) and a domain
  managed by Cloudflare.
- **For an Elegoo printer camera:** the
  [Elegoo integration fork](https://github.com/nict41/HACS-elegoo-integration), version
  **2.12.3.0 or newer**. Check it in HACS.

> [!WARNING]
> Never point this app, or anything else, straight at an Elegoo printer's camera. From
> 2.12.3.0, the integration holds the printer's single connection itself and shares the
> frames with everything in Home Assistant. Before that, each viewer opened its own
> connection, which could crash the camera.

## Setup

### 1. Create a Home Assistant token

1. Create a user for this app, without administrator rights, under **Settings → People →
   Users**. Any user works, but a separate one limits what a leaked token could do.
2. Log in as that user. On its profile page, open **Security → Long-lived access tokens →
   Create token**, and copy the token.

The app needs its own token because the Supervisor's API proxy, which most apps use, waits
for a complete response before passing it on. A camera stream never completes, so the app
connects to Home Assistant directly.

### 2. Configure and start the app

1. Set `camera_entity` to the camera to share, and `ha_token` to the token.
2. Set `access_key` to something long and random, such as the output of
   `openssl rand -hex 16`. Without one, anyone who learns the address can watch.
3. Start the app, then open `http://<Home Assistant address>:8096/?key=<your access key>`
   on your own network to check it.

If that address doesn't open, look up the host port under **Configuration → Network**. The
default is `8096`, but an app keeps the port it already had.

### 3. Point a Cloudflare tunnel at it

In the Cloudflare Zero Trust dashboard, open **Networks → Tunnels**, choose the tunnel your
Cloudflared app runs, and add a public hostname:

| Field | Value |
|---|---|
| Subdomain | For example `printer` |
| Domain | Your domain |
| Type | `HTTP` |
| URL | `<your Home Assistant LAN IP>:8096` |

Use the LAN IP address, such as `192.168.1.20`, not `localhost`: the tunnel runs in its own
container, where `localhost` is something else. Nothing else needs forwarding, and the
tunnel can't reach the rest of Home Assistant through this app.

### 4. Share the link

```text
https://printer.example.com/?key=<your access key>
```

## Options

| Option | Default | Description |
|---|---|---|
| `camera_entity` | `camera.centauri_carbon_2_chamber_camera` | The camera to share. |
| `page_title` | `3D Printer Cam` | Heading and browser tab title. Everyone with the link sees it. |
| `ha_token` | _(blank)_ | Long-lived access token used to read the camera. **Required.** |
| `core_url` | _(blank)_ | Home Assistant's address, if it isn't `http://homeassistant:8123`. Set it if Home Assistant uses another port or HTTPS, for example `https://homeassistant:8443`. |
| `fps` | `20` | Most frames per second sent to each viewer (1-20). |
| `access_key` | _(blank)_ | Secret the page asks for. **Set one before you share the page.** |
| `max_viewers` | `5` | How many people can watch at once (1-20). |

`fps` and `max_viewers` only affect your upload bandwidth. The camera still has one
connection, whatever you set. If your upload is slow, try 5 to 10 frames per second.

Restart the app after changing an option.

## What viewers see

![The page a viewer sees: the live camera picture with a viewer count](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/camera_share/docs/viewer.webp)

A live picture, the number of people watching and a status. There is nothing to click.

| Status | Meaning |
|---|---|
| **Live** | Frames are arriving. |
| **Connecting** | The camera is starting, which usually takes a few seconds. |
| **Offline** | The camera isn't sending. The page keeps trying. |
| **Busy** | `max_viewers` people are already watching. The page joins when one leaves. |
| **Paused** | The tab is in the background. It gives up its place and resumes when you return. |
| **No connection** | The viewer can't reach the app. The page reconnects by itself. |

Nobody needs to reload the page when the camera comes back.

## Access and privacy

- **The key is remembered.** After the first visit, a cookie keeps the viewer signed in
  for 30 days, so the address works without `?key=`. The cookie holds a hash, not the key.
- **To remove someone's access, change `access_key`** and restart the app. Every old link
  and cookie stops working.
- **Little is revealed.** The page shows a picture, a title and a viewer count, with no
  Home Assistant branding. Choose a title that doesn't say where you live.
- **The status address is open to anyone.** [`/healthz`](#web-addresses) needs no key, and
  its JSON includes the camera's entity ID and the last error message. If that matters to
  you, use Cloudflare Access as described below.
- **The token stays in the app.** Viewers can't choose another camera or reach any other
  part of Home Assistant.

To use logins instead of a shared key, add a **Cloudflare Access** policy to the hostname,
such as a one-time PIN for a list of email addresses. Keep the key set as well, in case the
policy is changed by mistake.

## Web addresses

| Path | What it returns |
|---|---|
| `/` | The page. |
| `/stream.mjpg` | The live MJPEG stream. It counts as a viewer. |
| `/snapshot.jpg` | The latest frame, if it is under five seconds old. Otherwise `503`: it never starts the camera. |
| `/healthz` | Status as JSON: camera state, viewers, age of the last frame, entity ID and last error. It needs no key and never starts the camera, so it suits an uptime monitor. |

The first three need the key. They answer `401` without one and `403` if it is wrong. Add
it as `?key=`.

## How it protects the camera

- **One subscription in total.** It opens when the first viewer arrives and closes about
  15 seconds after the last one leaves.
- **Stalled streams are closed.** When the printer's camera fails, its stream stays open
  but goes quiet. After 10 seconds without a frame, the app closes it.
- **Retries are spaced out.** The app waits 2 seconds before reconnecting, doubling to at
  most about a minute, and starts again from 2 once frames arrive.
- **Frames are skipped, not queued.** Each viewer gets the latest frame when ready for
  it, so a slow connection never holds up anyone else.

## Troubleshooting

### On the page

**Camera offline.** The camera has stopped sending. For an Elegoo printer, the log says
`no data for 10s - the printer's camera server has most likely stopped sending`. Restart
the printer to bring the camera back, but **only when it isn't printing**. The print itself
isn't affected.

**Stuck on Connecting.** Check the log for one of the messages below.

**It asks for the key again.** The browser refused the cookie, as private windows and some
extensions do. Use the full link with `?key=` each time.

**It works at home but not through the tunnel.** Check that the tunnel uses `HTTP`, the
machine's LAN IP address and the host port under **Configuration → Network**.

### In the log

| Message | What to do |
|---|---|
| `no ha_token set` | Create a token. See [step 1](#1-create-a-home-assistant-token). |
| `Home Assistant rejected ha_token (401)` | The token was revoked, or part of it is missing. Create a new one. |
| `Home Assistant returned 404` | Check `camera_entity` in **Developer tools → States**, and that its integration is loaded. |
| `Home Assistant returned 500`, or no boundary in the Content-Type | With an Elegoo printer, update the integration to 2.12.3.0 or newer. |
| `could not connect to Home Assistant` or `did not accept a connection` | Check that Home Assistant is running. Set `core_url` if Home Assistant uses HTTPS or another port. |
| `the frame hub is most likely stuck` | Reload the Elegoo integration. If that doesn't help, restart the printer when it isn't printing. |
| `RemoteProtocolError` | Home Assistant closed the stream. The app reconnects, so you can ignore it unless it repeats. |

## Backups and removal

The app stores nothing except its options, which include the Home Assistant token and the
access key. They are in the app's backups, so keep those private.

When you uninstall the app, also delete its token on the user's profile page, under
**Security → Long-lived access tokens**, and remove the public hostname from your
Cloudflare tunnel.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps)
to add this repository to Home Assistant, then install **Camera Share** from
the app store.
