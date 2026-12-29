# Android Dev

![Android Dev logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/android_dev/logo.png)

Android Dev runs the Android SDK, Java and Gradle as a Home Assistant app, and
offers build and phone control tools to AI coding agents such as Claude Code
through an MCP server. It also builds ESP32 firmware with PlatformIO.

Source code lives in `/share/android_dev/projects/<name>`, so any other app that can
reach `/share` can edit it directly.

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [Connecting a phone](#connecting-a-phone)
- [Building and installing an app](#building-and-installing-an-app)
- [Reading and controlling the screen](#reading-and-controlling-the-screen)
- [Tool reference](#tool-reference)
- [Faster builds](#faster-builds)
- [ESP32 builds (PlatformIO)](#esp32-builds-platformio)
- [Release signing](#release-signing)
- [Where files are kept](#where-files-are-kept)
- [Backups and removal](#backups-and-removal)
- [Troubleshooting](#troubleshooting)
- [Installation](#installation)

## Requirements

- An `amd64` Home Assistant host. The default options allow a
  build 6 GB of heap and three workers; lower them on a smaller machine.
- Several GB of free disk space for the SDK, Gradle and their downloads.
- An MCP client that can send an `Authorization` header, such as Claude Code.
- For phone control: a phone with Wireless debugging, or an emulator running on
  another computer.

## Setup

1. In **Configuration**, set `mcp_token` to a random secret of at least 32
   characters.
2. Turn on `accept_android_sdk_license` if you accept Google's Android SDK licence.
   Nothing is downloaded from the SDK until you do.
3. Start the app.
4. Register the server with your MCP client. For Claude Code running in another
   Home Assistant app:

   ```sh
   claude mcp add --transport http android-dev http://beb500c8-android-dev:8200/mcp --header "Authorization: Bearer YOUR_LONG_TOKEN"
   ```

> [!WARNING]
> Anyone with the token can run code in this app, because Gradle builds run project
> code, and can run commands on paired phones. Port 8200 is only reachable by other
> apps by default. Do not publish it.

5. Ask your agent to call `status`. It shows how far the SDK setup has got. The first
   start downloads the SDK and Gradle, so wait for it to finish before you build.

SDK archives and the Gradle distribution are verified before they are installed.

## Options

| Option | Default | Description |
|---|---|---|
| `accept_android_sdk_license` | `false` | Accept Google's Android SDK licence and allow SDK downloads. |
| `mcp_token` | _(blank)_ | Secret required by every MCP request, at least 32 characters. |
| `gradle_max_heap_gb` | `6` | Largest Java heap for a Gradle build, in GB (2-16). |
| `gradle_max_workers` | `3` | Gradle workers that may run in parallel (1-4). |
| `gradle_job_timeout_minutes` | `60` | Longest time one job may run, including PlatformIO jobs (5-240). |
| `gradle_daemon_idle_minutes` | `180` | How long an idle Gradle daemon stays running (10-720). A warm daemon saves roughly 20-60 s on the next build, and costs only memory. |
| `fast_screen_reads` | `true` | Read the device's screen through a small helper app. See [How screen reads work](#how-screen-reads-work). |

Restart the app after changing an option. That stops a running build and drops queued ones.

Builds run at low CPU priority, so Home Assistant should stay responsive. If it
doesn't, lower the heap and worker options.

## Connecting a phone

1. On the phone, turn on Developer options and **Wireless debugging**.
2. Choose **Pair device with pairing code**, and pass the address, port and code it
   shows to `adb_pair`. You only do this once.
3. Go back to the main Wireless debugging screen, and pass the address and port
   shown there to `adb_connect`. This is a different port from the pairing one.

Android can change these ports, so check the phone each time. If several devices are
connected, give the device ID to the tools that act on one.

**Over Tailscale:** use the phone's `100.x` address with the port shown on the
phone. The phone must still be on Wi-Fi, because Android only offers Wireless
debugging there.

**Emulators:** the app doesn't run one itself. An emulator on another computer works
like a phone: call `adb_connect` with its `host:5555`.

## Building and installing an app

1. Write the project under `/share/android_dev/projects/<name>`.
2. Run `gradle_wrapper` once.
3. Start a build with `gradle_run`. It returns a job ID straight away.
4. Call `job_wait` with that ID. It returns as soon as the build finishes, or after
   45 seconds by default, so call it again if the build is still running.
5. Find the APK with `list_artifacts`, and install it with `install_apk`.
6. Open it with `launch`, and check it with `logcat` or `screenshot`.

AGP 9.5.0, compileSdk 36 and Gradle 9.9.0 are known to work on JDK 21.

**Queueing.** One job runs at a time. Up to five more wait in a queue and start by
themselves; the reply gives each one's `position`. `job_cancel` stops a job or
removes it from the queue. Restarting the app drops queued jobs.

**Waiting without MCP.** Each job also writes
`/share/android_dev/jobs/<job_id>.json` when it starts and ends.

## Reading and controlling the screen

| Tool | What it does |
|---|---|
| `ui_dump` | Lists what is on screen, one line per element. Usually enough without a screenshot. |
| `screenshot` | Takes a picture. With `elements=True` it returns the list as well. |
| `tap_text` | Waits for an element with this text or description, then taps it. |
| `tap`, `swipe` | Act on device pixels. The screenshot result says how far its preview is scaled. |
| `input_text`, `key_event` | Type and press keys. Text is ASCII only, and a literal `%s` types a space. |
| `wait_for_text` | Waits for text to appear, or to go with `gone=True`. Use it instead of fixed sleeps. |
| `ui_steps` | Runs a whole sequence in one call and returns the final screen. |
| `run_tests`, `test_result` | Run instrumented tests and return a short pass or fail summary. |
| `logcat` | Reads the log. `crashes_only=True` shows only crashes. |
| `adb_push` | Copies a test file from `/share/android_dev/testdata` to `/data/local/tmp/` or `/sdcard/` on the device. |
| `adb_pull` | Copies a file from the device to `/share/android_dev/pulls`. With `package`, it can read a debuggable app's private files. |
| `emulator_reset` | Returns a network emulator to its clean snapshot. |

### The `ui_dump` format

```text
540,260 edit hint "Where to?" #to [focused]
```

Each line gives the tap point in device pixels, the kind (`btn`, `edit`, `check`,
`switch`, `scroll` or `text`), the label, the resource ID and any flags (`off`, `on`,
`selected`, `focused`). Layout-only elements, the keyboard and system bars are left
out. `raw=True` returns the full XML, which is about ten times longer.

### Running several steps

`ui_steps` stops at the first step that fails and says which one it was:

```json
[
  {"tap_text": "To"},
  {"type": "Peak"},
  {"wait_for": "The Peak"},
  {"tap_text": "The Peak"},
  {"tap_text": "Find journeys"},
  {"wait_for": "Option 1", "timeout": 30}
]
```

### Tests and installs

- `run_tests(package, test_class=...)` returns each failure's message and the top of
  its stack. The full output goes to `/share/android_dev/testruns/<id>.txt`. Long
  runs return an ID for `test_result`.
- `install_apk` skips the install if the device already has the identical APK. Use
  `force=True` to reinstall it.

### Resetting an emulator

`emulator_reset` takes about 15 seconds. The computer running the emulator must watch
for `/data/local/tmp/reset-to-clean`, and answer in `/data/local/tmp/reset-done` with
`OK ...` or `FAILED ...`. Apps and their data go back to when the snapshot was saved,
so reinstall newer APKs afterwards. Check that nobody else is using the emulator
first.

### How screen reads work

Reads go through a small helper app, `com.nicholastoo.uihelper`, which is built on
first use and installed on the device. A read takes about 0.1 seconds, where
Android's own `uiautomator dump` takes about 2.

The helper holds the device's only UiAutomation connection, so an instrumented test
started outside this app fails while it runs. It exits after two idle minutes, and
`ui_helper_stop` stops it at once. `adb_shell` with `am instrument` or `uiautomator`,
and Gradle's `connected*` tasks, stop it first. If it can't start, reads fall back to
`uiautomator dump`. Turn it off with `fast_screen_reads`.

## Tool reference

Every tool that acts on a device takes an optional `device`, the ID `adb_devices` shows.
You need it only when more than one is connected.

### Setup and projects

| Tool | What it does |
|---|---|
| `status` | Shows SDK setup progress, the Java version, free disk space, connected devices, and the running and queued jobs. |
| `sdk_setup` | Runs or repeats the SDK and Gradle setup in the background. |
| `sdk_list` | Lists the installed SDK packages. |
| `sdk_install` | Installs more, for example `["platforms;android-36"]`. |
| `list_projects` | Lists the folders in `/share/android_dev/projects`. |

### Builds

| Tool | What it does |
|---|---|
| `gradle_wrapper` | Creates a project's Gradle wrapper. |
| `gradle_run` | Starts Gradle tasks, with optional `args` and `signing_keystore`. |
| `pio_run` | Starts a [PlatformIO build](#esp32-builds-platformio). |
| `job_wait` | Waits up to `timeout_seconds` (1-290, default 45) for a job, then returns its state and the end of its log. |
| `job_status` | Returns the same without waiting. |
| `job_cancel` | Stops a running job, or removes a queued one. |
| `list_artifacts` | Lists a project's APKs, AABs and report pages, newest first. |
| `pio_artifacts` | Lists a PlatformIO environment's firmware files, newest first. |
| `keystore_create`, `keystore_list` | Create and list [signing keystores](#release-signing). |

### Devices and apps

| Tool | What it does |
|---|---|
| `adb_pair`, `adb_connect`, `adb_disconnect` | Pair with, connect to and disconnect from a device. |
| `adb_devices` | Lists the connected devices. |
| `install_apk` | Installs an APK from the projects folder. `grant_permissions=True` also grants its runtime permissions. |
| `uninstall` | Removes an app **and its data**. |
| `launch`, `force_stop` | Open and stop an app. |
| `adb_shell` | Runs a command in the device's shell. |
| `ui_helper_stop` | Stops the [screen helper](#how-screen-reads-work). |

[Reading and controlling the screen](#reading-and-controlling-the-screen) lists the rest.

### Limits

| Limit | Value |
|---|---|
| Jobs running, and waiting | 1, and 5 |
| `ui_steps` | 30 steps |
| `wait_for_text` | 120 seconds |
| `adb_shell` | 300 seconds, and the last 200 lines of output |
| `logcat` | 5,000 lines (300 by default) |
| `adb_push` | 50 MB |
| `adb_pull` | 200 MB |
| Files kept | The newest 50 screenshots, 50 job states and 100 pulled files |

## Faster builds

What a build runs matters more than any setting, especially on a small home server:

- Build `assembleDebug` while iterating. Release builds add R8 and lint, which are often
  half the time; keep them for publishing.
- Run tests in their own job when you need them, not bundled into every build.
- Turn on `org.gradle.configuration-cache=true` and `org.gradle.caching=true` in the
  project's `gradle.properties`.
- Native code: build only the ABI you need (`arm64-v8a` for a phone, `x86_64` for an
  emulator), and use ccache (below).
- Keep every project on the same Gradle version (the wrapper's `distributionUrl`).
  Gradle daemons can only be reused by the same version, so switching between projects
  on different versions starts a cold daemon and keeps two in memory.
- Don't run `clean`: it throws away everything the caches and incremental compilers
  would reuse.
- Pass `--profile` to see where the time goes; the report is written to
  `build/reports/profile/` in the project.

### ccache for native code

`ccache` is installed. A project opts in by passing it as the CMake compiler launcher:

```kotlin
externalNativeBuild { cmake { arguments += listOf("-DCMAKE_C_COMPILER_LAUNCHER=ccache", "-DCMAKE_CXX_COMPILER_LAUNCHER=ccache") } }
```

The cache is in `/data/ccache` (5 GB cap, excluded from backups). Paths are hashed
relative to `/share/android_dev/projects`, so a new `.cxx/<hash>` folder after a Gradle,
AGP or CMake-argument change still hits the cache.

## ESP32 builds (PlatformIO)

The app also compiles ESP32 firmware with PlatformIO 6.2.0. Use it from any container that can't run the
xtensa toolchain itself, such as the Alpine-based Claude Code app.

### Where projects can live

`pio_run` and `pio_artifacts` take the project's **absolute path**, not a project name like the Gradle
tools. The path must contain `platformio.ini` and be inside an allowed root:

- `/share/android_dev/projects` (any project under it)
- `/share/elekstube-repo` (an extra default, for [HA Tubes](https://github.com/nict41/HA-Tubes))

Symlinks and `..` are resolved first, so they can't reach anywhere else. There is no option to add
another root, so put new projects under `/share/android_dev/projects`.

### Workflow

1. Edit the source directly under `/share/...` from your own container.
2. `pio_run(path="/share/android_dev/projects/my-device", environment="esp32dev")` starts the build and returns a
   `job_id` straight away. Leave out `environment` to build every environment in `platformio.ini`,
   which is much slower. Pass PlatformIO targets with `targets`, for example `["buildfs"]` for the
   filesystem image or a project's own custom targets such as `["release"]`.
3. Call `job_wait(job_id, tail_lines=400)`, again if the build is still running. The log tail is where
   compiler errors and warnings appear, so search it for `error:` and `warning:`. `job_cancel` stops
   a build.
4. `pio_artifacts(path, environment)` lists `firmware.bin`, `firmware.elf`, `partitions.bin`,
   `bootloader.bin`, `littlefs.bin` from `.pio/build/<environment>/`, plus any `releases/*.bin`,
   newest first.

### What the build environment does

- `CI=1` is set. Some projects behave differently under it, for example by failing
  the build when their web pages can't be built.
- Node.js and npm are installed for projects that build web assets.
- `PLATFORMIO_CORE_DIR=/data/platformio` holds the platforms, toolchains and libraries. The first build
  of a platform downloads about 1 GB there; later builds reuse it. It's excluded from backups.
- Telemetry is off.
- Builds run as root inside this app, so `.pio/` and any `node_modules/` in the project are
  created by root. Keep both in the project's `.gitignore`.
- Gradle and PlatformIO share **one job slot and its queue**: a `pio_run` or `gradle_run` started while
  a job is running waits in the queue and starts by itself. The timeout is the `gradle_job_timeout_minutes` option.

### Limits

- **No flashing or serial monitor.** The app has no USB access to the device, so the `upload` and
  `monitor` targets don't work. Flash the built files another way: over Wi-Fi if the firmware supports
  it, or from a computer with USB (esptool or a web flasher).
- Only `amd64`, like the rest of the app.

## Release signing

Create a signing keystore with `keystore_create`. It returns the keystore's SHA-256
fingerprint, but never its generated passwords. To sign a build, pass
`signing_keystore` to `gradle_run`, and read these variables in your `signingConfigs`:

```kotlin
signingConfigs {
    create("release") {
        System.getenv("ANDROID_SIGNING_STORE_FILE")?.let { storeFile = file(it) }
        storePassword = System.getenv("ANDROID_SIGNING_STORE_PASSWORD")
        keyAlias = System.getenv("ANDROID_SIGNING_KEY_ALIAS")
        keyPassword = System.getenv("ANDROID_SIGNING_KEY_PASSWORD")
    }
}
```

The `?.let` keeps debug builds working when no keystore is supplied.

> [!IMPORTANT]
> Keystores are included in this app's backups, but the app holds the only copy.
> Without it you may not be able to update an app you have already published, so keep
> a separate, secure backup.

## Where files are kept

| Folder | Contents |
|---|---|
| `/share/android_dev/projects` | Projects |
| `/share/android_dev/screenshots` | Screenshots |
| `/share/android_dev/jobs` | The state of each job |
| `/share/android_dev/testdata` | Files for `adb_push` |
| `/share/android_dev/pulls` | Files copied by `adb_pull` |
| `/share/android_dev/testruns` | Full test output |
| `/data/android-sdk`, `/data/gradle`, `/data/tools` | SDK, Gradle downloads and Gradle itself |
| `/data/platformio` | PlatformIO platforms, toolchains and libraries |
| `/data/ccache` | C and C++ compiler cache |
| `/data/adb` | adb keys, which identify this app to paired phones |
| `/data/jobs` | Build logs |
| `/data/keystores` | Signing keystores |

## Backups and removal

The app's backups hold its options, signing keystores, adb keys and build logs. They leave
out the SDK, Gradle, PlatformIO and the compiler cache, which the app downloads or builds
again after a restore. Your projects are in `/share`, so include the share folder in your
Home Assistant backups.

> [!CAUTION]
> Uninstalling the app deletes everything in `/data`, **including your signing
> keystores**. Without its keystore you can't release an update to an app that people
> already have installed. Make a backup of this app before you uninstall it. The
> folders in `/share` stay.

## Troubleshooting

**MCP requests fail with HTTP 503.** `mcp_token` is missing or shorter than 32
characters. The app keeps running, but MCP stays off until you set one.

**MCP requests fail with HTTP 401.** The token your client sends doesn't match
`mcp_token`.

**SDK tools are missing.** Turn on `accept_android_sdk_license`, then call `status`,
which shows anything that isn't set up.

**`adb_connect` can't reach the phone.** Check the port on the main Wireless
debugging screen, as it changes, and make sure the phone is on Wi-Fi.

**`gradle_run` says the project has no `./gradlew`.** Run `gradle_wrapper` once.

**A build stops partway or the host slows down.** The machine may be short of memory. Lower
`gradle_max_heap_gb` and `gradle_max_workers`.

**A build reaches the time limit.** Raise `gradle_job_timeout_minutes`.

**An instrumented test fails to start.** Something else is using UiAutomation. Call
`ui_helper_stop` and try again.

**The first build is slow.** It downloads the SDK, Gradle and dependencies. Later
builds reuse them.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **Android Dev** from the app store.
