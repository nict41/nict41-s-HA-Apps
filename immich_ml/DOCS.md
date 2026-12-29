# Immich Machine Learning (OpenVINO)

![Immich Machine Learning logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/immich_ml/logo.png)

Runs the machine-learning part of [Immich](https://immich.app/), such as face detection
and smart search, on an Intel graphics chip instead of the CPU. An existing Immich server
sends its jobs here.

This app is **not** an Immich server. You need one already, such as the "Immich
(all-in-one)" app.

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [Checking that the GPU is used](#checking-that-the-gpu-is-used)
- [Keeping versions in step](#keeping-versions-in-step)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Backups and removal](#backups-and-removal)
- [How it works](#how-it-works)
- [Installation](#installation)

## Requirements

- An `amd64` Home Assistant host with an Intel graphics chip at `/dev/dri`, such as the
  Intel N100.
- An Immich server of the **same version** as this app. See [Keeping versions in
  step](#keeping-versions-in-step).
- Several GB of free disk space for the models, and spare memory. OpenVINO uses noticeably
  more RAM than running the same models on the CPU.

## Setup

1. Start the app.
2. In Immich, open **Administration → Settings → Machine Learning Settings**. Add
   `http://<Home Assistant IP address>:3003` as the **first** URL, and keep the server's
   own URL after it. Immich uses the next URL if the first one doesn't answer.
3. Start a job, for example **Face Detection** for missing photos. The first job downloads
   the models, which can be a few GB, so it takes longer.
4. [Check that the GPU is used](#checking-that-the-gpu-is-used).

## Options

| Option | Default | Description |
|---|---|---|
| `workers` | `1` | Worker processes (1-8). Each loads its own copy of the models, so more workers use more memory. |
| `model_ttl` | `300` | Seconds before an idle model is unloaded to free memory. `0` keeps models loaded. |
| `worker_timeout` | `300` | Seconds before a worker that isn't responding is restarted. Raise it if large jobs or model downloads are cut off. |

Restart the app after changing an option.

## Checking that the GPU is used

Watch the app's log while Immich runs a job. When the graphics chip is working, you see
lines like this:

```text
iGPU active: 350 MHz (OpenVINO is using the GPU)
```

**Trust these lines rather than the list of providers.** The log also shows this:

```text
Available ORT providers: ['OpenVINOExecutionProvider', 'CPUExecutionProvider']
```

It only means that OpenVINO is available, not that it did any work.

## Keeping versions in step

The app has the same version number as the Immich release it contains: `v3.4.1-openvino`
is for Immich 3.4.1. Mixing versions can make jobs fail.

- **Before you update Immich,** check that this app has an update to the same version,
  and update both together.
- **If the app is behind,**
  [open an issue](https://github.com/nict41/nict41-s-HA-Apps/issues) to ask for the new
  version. Until then, remove its URL from Immich's settings so jobs run on the server.

Your Immich version is shown at the bottom of its web page, and this app's is on its
**Info** tab.

## Security

> [!WARNING]
> Port `3003` has no login. Any device on your network can send it jobs, so don't forward
> it to the internet.

If your Immich server is another app on the same machine, it can still use this address. You
can change the port under **Configuration → Network**. Update the URL in Immich to match.

## Troubleshooting

**No `iGPU active` lines appear during a job.**

1. Check that Immich lists this app's URL first, and that the job really ran.
2. Check that the host has `/dev/dri`. In a virtual machine, you have to pass the graphics
   chip through to it.
3. Look earlier in the log for errors that mention `level-zero`, `oneAPI` or `zeInit`,
   which come from the graphics driver.

**`GPU frequency file not visible inside this container`.** The app looks for the first
graphics card, `card0`, and your host uses another number. Jobs still work, but the app
can't report on the GPU. Running `ls /sys/class/drm/` on the host shows its number.

**Immich can't reach the app.** Use the Home Assistant machine's IP address, not
`localhost`, which would mean the Immich server's own container.

**Jobs fail after an Immich update.** The versions may no longer match. See [Keeping
versions in step](#keeping-versions-in-step).

**Workers are killed or the host runs out of memory.** Set `workers` to `1` and lower
`model_ttl`.

## Backups and removal

The app keeps its models in `/data/model-cache`, so they survive restarts and updates.
They are included in the app's backups, which makes those large. Uninstalling the app
deletes them. They hold no photos or personal data, and are downloaded again when needed.

Before you uninstall the app, remove its URL from Immich.

## How it works

The app is Immich's official
[`immich-machine-learning`](https://github.com/immich-app/immich/pkgs/container/immich-machine-learning)
image with the `-openvino` tag. It adds a start-up script, which passes the options to
Immich, and the security updates published since the image was built. Immich's own code is
unchanged.

For GPU access, the app needs both `video: true` and explicit `/dev/dri` devices. With the
devices alone, OpenVINO was listed as available on Home Assistant OS, but the GPU never did
any work.

Because the version always matches Immich's, a change to this app's settings files alone
doesn't appear as an update. If the changelog says a change needs it, note your options,
then uninstall the app and install it again.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps)
to add this repository to Home Assistant, then install **Immich Machine
Learning (OpenVINO)** from the app store.
