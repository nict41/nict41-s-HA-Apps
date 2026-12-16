# Teams Presence

Shows your Microsoft Teams status in Home Assistant without an Azure app registration, so it works where your company won't approve one.

## How it works

The app runs Chromium on a virtual screen and opens Teams web. You sign in once through the app's sidebar page, which shows that browser live. After that, the app reads your status from your profile picture in Teams every few seconds. That picture shows your overall status across all your devices, so your work laptop still decides it. The app then publishes the status over MQTT.

Nothing is installed on your work PC, and no tokens or app IDs are borrowed: it is the same as having Teams web open on a personal computer.

## Before you start

- Signing in to teams.microsoft.com must work from a personal device. If your company blocks unmanaged devices, it will be blocked here too.
- You need an MQTT broker (the Mosquitto broker app) and the MQTT integration.

## Setup

1. Install and start the app.
2. Open **Teams Presence** in the sidebar. The page shows the app's browser.
3. Sign in to your work account, complete MFA, and choose **Yes** on "Stay signed in?".
4. When Teams has loaded, the bar at the top shows your status. You can close the page.

## Entities

| Entity | What it shows |
|---|---|
| `sensor.teams_presence` | What Teams shows: Available, Busy, In a call, In a meeting, Presenting, Do not disturb, Focusing, Be right back, Away, Out of office, Offline, Signed out, Unknown |
| `sensor.teams_availability` | The basic state: Available, Busy, DoNotDisturb, BeRightBack, Away, Offline, Unknown |
| `binary_sensor.teams_in_call` | On during a call, meeting or presentation |
| `binary_sensor.teams_ringing` | On while a call is ringing; `caller` attribute = who is calling, when Teams shows it |
| `binary_sensor.teams_signed_in` | Off when the sign-in has lapsed and you need to sign in again |

`sensor.teams_presence` also has `availability` and `out_of_office` attributes. Teams shows "Out of office" next to your status when automatic replies are on.

All entities go unavailable while the app is stopped.

## Options

| Option | Default | Meaning |
|---|---|---|
| `teams_url` | `https://teams.microsoft.com/v2/` | Page the browser opens |
| `poll_seconds` | 2 | How often the status is read |
| `reload_hours` | 24 | Reload Teams this often to keep it healthy (0 = never). Never while you are signing in |
| `debug` | false | Log what the app finds on the page |

## Privacy and safety

- The browser profile, which holds your sign-in, is stored in the app's data folder and **left out of Home Assistant backups**. After a restore you sign in again.
- Only Home Assistant's ingress proxy can open the sidebar page. The browser's control port and screen server listen on loopback only.
- Notifications, microphone, camera, sound and the password manager are switched off in the browser. Calls may still show as ringing on this "device", but it cannot answer them.
- The browser runs as an unprivileged user.

## Limits

- The status is read from how Teams web draws it. A Teams update can break that; the status then shows `Unknown`, and the log lists what the app found so it can be fixed.
- Your company decides how long a sign-in lasts. When it lapses, `binary_sensor.teams_signed_in` turns off and you sign in again from the sidebar.
- Uses about 300–500 MB of memory while running.
