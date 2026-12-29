# CPU Performance Governor

![CPU Performance Governor logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/cpu_governor/logo.png)

Sets the host CPU's [cpufreq scaling
governor](https://www.kernel.org/doc/html/latest/admin-guide/pm/cpufreq.html),
`performance` by default, so CPU-heavy jobs get the full clock speed. It applies the
governor each time it starts, including after the host restarts.

## Contents

- [Is it for you?](#is-it-for-you)
- [Security](#security)
- [Setup](#setup)
- [Options](#options)
- [Checking that it worked](#checking-that-it-worked)
- [How it works](#how-it-works)
- [Troubleshooting](#troubleshooting)
- [Going back and removing the app](#going-back-and-removing-the-app)
- [Installation](#installation)

## Is it for you?

Home Assistant OS can leave the CPU on the `powersave` governor. On the Intel N100 mini PC
this app was written for, that held the cores at about 2.5 GHz under sustained load
instead of the 3.4 GHz they can reach. Long CPU-heavy jobs gain most, such as the
[Immich ML](https://github.com/nict41/nict41-s-HA-Apps/tree/main/immich_ml) app working
through a backlog of photos.

The cost is higher power use and more heat. If your system is mostly idle, you don't need
this app.

## Security

> [!WARNING]
> This app is highly privileged. It has full hardware access and access to the host's
> Docker socket, which amounts to full control of the machine. Install it only if you are
> comfortable with that.

It uses Docker only to manage one helper container, `cpu-governor-performance`. Changing
a kernel setting on the host isn't possible with fewer permissions; [How it
works](#how-it-works) explains why.

## Setup

1. On the app's **Info** tab, turn **Protection mode** off. Home Assistant doesn't give an
   app access to Docker while it is on.
2. Leave **Start on boot** on, so the governor is applied after every host restart.
3. Start the app and [check the log](#checking-that-it-worked).

## Options

| Option | Default | Description |
|---|---|---|
| `governor` | `performance` | The governor to apply to every core. |

Which governors you can use depends on the host's cpufreq driver. `intel_pstate`, used by
the N100, offers `performance` and `powersave`. Others may add `ondemand` and
`conservative`. To see the ones your host offers, run this in a terminal app:

```sh
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors
```

Restart the app after changing the option.

## Checking that it worked

The log normally shows this:

```text
Requested CPU scaling governor: performance
Direct write to scaling_governor unavailable (read-only /sys, as expected on this install) - using a privileged Docker sidecar instead.
Launching privileged sidecar 'cpu-governor-performance' to set governor=performance...
Sidecar 'cpu-governor-performance' started.
cpu0 scaling_governor now reads: performance (target: performance)
```

The last line is read back from the host, so it confirms the change. You can also check
every core from a terminal app:

```sh
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
grep MHz /proc/cpuinfo
```

The first command should print `performance` for each core. The second shows the clock
speeds, which should reach the CPU's maximum under load.

### The real test: a full host reboot

The point of this app is **persistence across a host reboot**, not just
an app restart. After it's installed and running, actually reboot the HA
host (**Settings → System → Hardware → power menu → Reboot Host**, or
`ha host reboot`), wait for it to come back, and re-check
`scaling_governor`. It should read `performance` again with no manual
action - restored by this app's `boot: auto` (and, as a backup, the
sidecar's own `--restart unless-stopped`).

## How it works

The Supervisor mounts `/sys` read-only inside every app, even one that declares
`full_access` and the `SYS_ADMIN`, `SYS_RAWIO`, `SYS_RESOURCE` and `SYS_MODULE`
capabilities. Writing the governor from inside an app then fails with `Read-only file
system`. Only Docker's own `--privileged` flag gives a writable `/sys`, and an app can't
ask for that.

So the app tries two ways, and logs which one it used:

1. **Direct write.** It writes the governor for every core and reads it back. This
   currently fails, as above, but would be used if a future Supervisor allowed it.
2. **Helper container.** Through the Docker API, it starts a small Alpine container named
   `cpu-governor-performance` with `--privileged --pid=host`, which sets the governor and
   then idles.

The helper container keeps running, with the restart policy `unless-stopped`, so Docker
also starts it again after a host restart. The app removes and recreates it on every
start, so there is never more than one. It replaces any existing container with that name.

> [!NOTE]
> For developers: don't add `host_pid: true` to this app. It doesn't make `/sys` writable,
> and it stops the app from starting with `s6-overlay-suexec: fatal: can only run as pid 1`,
> because the base image's init has to be PID 1. Only the helper container needs the
> host's PID namespace.

## Troubleshooting

**`Cannot reach the host Docker API`.** Protection mode is on. Turn it off on the app's
**Info** tab and start the app again.

**`Failed to start the 'cpu-governor-performance' sidecar container`.** The first start
downloads the `alpine` image, so check that the host has internet access.

**`No scaling_governor files visible`.** The host doesn't offer CPU frequency control.
This is usual in a virtual machine, where the setting belongs to the computer running it.

**The last log line shows a different governor from the target.** The host's driver
doesn't support the one you chose. See [Options](#options).

## Going back and removing the app

The helper container outlives the app: stopping or uninstalling the app leaves the
governor as it is. To go back to the host's default:

1. Set `governor` to `powersave`, or whichever governor your host used before, and restart
   the app.
2. Check the log, then uninstall the app.
3. Remove the `cpu-governor-performance` container, for example with the Portainer app.
   Until you do, it applies the governor again each time the host starts.

The app stores nothing except its one option.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to
add this repository to Home Assistant, then install **CPU Performance
Governor** from the app store.
