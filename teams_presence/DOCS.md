# Teams Presence

Shows your Microsoft Teams status in Home Assistant, including incoming calls, without an Azure app registration. It works even where your company won't approve one.

Nothing is installed on your work PC, and no tokens or app IDs are borrowed. The app simply keeps Teams web open, signed in as you, the same as you could on a personal computer, and reads what it shows.

## Before you start

- Signing in to teams.microsoft.com must work from a **personal** device. If your company blocks unmanaged devices, it will be blocked here too. Try it in a browser on your own phone or laptop first.
- You need an MQTT broker (the Mosquitto broker app) and the MQTT integration. The entities are created through MQTT discovery.

## Setup

1. Install and start the app.
2. Open the app's page: **Settings → Apps → Teams Presence → Open web UI**. To get a sidebar entry instead, turn on **Show in sidebar** on that screen. The page shows the app's browser live.
3. Sign in to your work account, complete MFA, and choose **Yes** on "Stay signed in?".
4. When Teams has loaded, the bar at the top of the page shows your status. You can close the page; the app keeps running.

## Entities

| Entity | What it shows |
|---|---|
| `sensor.teams_presence` | What Teams shows: Available, Busy, In a call, In a meeting, Presenting, Do not disturb, Focusing, Be right back, Away, Offline, Signed out, Unknown. Attributes: `availability`, `out_of_office` |
| `sensor.teams_availability` | The basic state: Available, Busy, DoNotDisturb, BeRightBack, Away, Offline, Unknown |
| `binary_sensor.teams_in_call` | On during a call, meeting or presentation |
| `binary_sensor.teams_ringing` | On while a call is ringing. Attribute `caller` = who is calling, when Teams shows it |
| `binary_sensor.teams_signed_in` | Off when the sign-in has lapsed and you need to sign in again |

All entities go **unavailable** while the app is stopped. Treat that as "unknown", not as "off".

## How it works

### The parts

Everything runs inside the app's container:

| Part | Job |
|---|---|
| **Xvfb** | A virtual screen (1280×800) for the browser to draw on. |
| **Chromium** | Opens Teams web. Its profile, which holds your sign-in cookies, is kept in the app's data folder, so you stay signed in across restarts and updates. |
| **x11vnc + noVNC** | Show that virtual screen on the app's web page, so you can sign in and see what the browser sees. |
| **The reader** (Python) | Every `poll_seconds` it runs a small script inside the Teams page over Chromium's DevTools port, which listens on loopback only. It works out your status from the result and publishes it over MQTT. |

The reader only **reads** the page. It never clicks, types or answers anything.

### Your status

Teams draws your own status on your profile picture, top right (Microsoft calls this the "me control"). For accessibility, that button carries a text label that screen readers use, for example:

> `Your profile, status Available, Out of office`

and the coloured dot on it has its own label, such as `available`.

The reader collects every label on that control, then:

1. Takes the word or words right after **"status"** ("Available" above) and matches them against the known statuses: Available, Busy, In a call, In a meeting, Presenting, Do not disturb, Focusing, Be right back, Away, Offline.
2. If there's no "status …" part, it falls back to looking for those phrases anywhere in the labels, most specific first, so "In a call" wins over a plain "Busy".
3. Maps the status to a basic **availability**. For example, In a call / In a meeting → Busy, and Presenting / Focusing → DoNotDisturb.

The profile picture shows your **overall** status across all your devices. So when you join a call on your work laptop or phone, this browser sees "In a call" too.

### Out of office

When automatic replies are on, Teams adds "Out of office" to the same label, after your status. The app reports that as the `out_of_office` attribute. Your status stays what it really is, for example Available.

### In a call

`binary_sensor.teams_in_call` is on when the status is **In a call**, **In a meeting** or **Presenting**. These come from the same profile label.

### Incoming calls

This browser is a signed-in Teams client, so an incoming call rings here too, alongside your other devices. Teams web then shows an in-page pop-up with **Accept** and **Decline** buttons. It does this even though browser notifications and sound are switched off.

The reader looks for that pop-up:

1. It finds an **Accept** (or Answer) button, and the nearest container around it that also holds a **Decline** (or Reject) button.
2. It requires that container, or one a few levels up, to mention a **call**. That way an "Accept / Decline" on a calendar invite isn't mistaken for a call.
3. It widens to the whole pop-up and reads its text for the caller's name. It looks for "Incoming call from Jo Smith" or "Jo Smith is calling you"; then for a phone number (unsaved callers show as a number); otherwise it takes the first short line that isn't call or button wording (such as "More options" or "External").

`binary_sensor.teams_ringing` is on while the pop-up is there, so it turns off when you answer, decline or miss the call on any device. With the default 2-second check, the start of a ring is caught within about 2 seconds.

### Signed in or not

If the browser is on a Microsoft sign-in page (login.microsoftonline.com and similar), you're signed out. `binary_sensor.teams_signed_in` turns off and the status reads "Signed out". It turns back on once Teams shows your status again.

### Keeping it healthy

- If Chromium, the virtual screen or the screen server stops, it is restarted within a few seconds.
- If Teams shows no status for 5 minutes, the page is reloaded. If the browser has wandered off Teams, it goes back.
- If a busy status (In a call, In a meeting, Presenting) hasn't changed for 30 minutes, the page is reloaded to check it. Teams web sometimes keeps showing a call after it has ended, for example when the call was on another device.
- Every `reload_hours` (default 1) the page is reloaded, to catch a status that has gone stale and to keep Teams web from slowing down over time.
- While a reload the app started is loading (up to 90 seconds), the last status is kept, so Home Assistant doesn't see a brief "Unknown". A sign-in page always comes through straight away.
- The app **never** reloads while you are on the sign-in page, so it can't interrupt you mid sign-in.

### What goes over MQTT

| Topic | Payload |
|---|---|
| `teams_presence/state` | JSON: `status`, `availability`, `signed_in`, `in_call`, `out_of_office`, `ringing`, `caller` (retained) |
| `teams_presence/availability` | `online` / `offline`. The broker sets `offline` if the app stops (last will) |
| `homeassistant/<component>/teams_presence/<entity>/config` | Discovery for the five entities, sent again when Home Assistant restarts |

## Options

| Option | Default | Meaning |
|---|---|---|
| `teams_url` | `https://teams.microsoft.com/v2/` | Page the browser opens |
| `poll_seconds` | 2 | How often the page is read |
| `reload_hours` | 1 | Reload Teams this often to keep the status fresh (0 = never). Never while you are signing in |
| `debug` | false | Log the labels found on the profile control each time they change |

## Troubleshooting

- **Status stays `Unknown` while signed in:** Teams has changed how it labels the profile picture. The log shows `No status found in labels: [...]`; those labels are what the parser needs to match.
- **Wrong status:** turn on `debug` and restart the app. The log then shows `Labels (me-control): [...]`, the exact text the status was read from.
- **Ringing not detected, or caller missing:** the log prints a `Call capture: found=… strings=… hints=…` line whenever anything call-like appears on the page. Make a test call and check that line: `found=False` with hints means the pop-up wasn't recognised, and `strings` shows what it contains.
- **"Failed to connect to server" on the app page:** the browser view hasn't started yet. Wait a few seconds and reload the page.
- **The warning bar "You are using an unsupported command-line flag: --no-sandbox":** expected; see below.

## Privacy and safety

- The browser profile, which holds your sign-in, is stored in the app's data folder and **left out of Home Assistant backups**. After a restore you sign in again.
- Only Home Assistant's ingress proxy can open the app's page; anything else on the internal network is refused. The DevTools port and the screen server listen on loopback only.
- Browser policy switches off notifications, microphone, camera, autoplay, sync and the password manager. Calls ring on this "device", but it cannot answer them.
- Chromium runs as an unprivileged user, with `--no-sandbox` because Home Assistant app containers can't provide its sandbox. It only ever opens Teams and Microsoft's sign-in pages.
- The log can contain your name and callers' names, from the labels. It stays on your Home Assistant.

## Limits

- Everything is read from how Teams web **draws** it, not from a Microsoft API. A Teams update can change those labels. The affected entity then shows `Unknown` or stops detecting, and the log shows what the app found so it can be fixed.
- Your company decides how long a sign-in lasts. When it lapses, `binary_sensor.teams_signed_in` turns off and you sign in again from the app's page.
- Uses about 300–500 MB of memory while running.
