# Changelog

## 0.3.4

Fewer calls and less output for agents.

- **`ui_steps`**: a whole UI flow in one call. A list of steps (`tap_text`, `tap`, `type`, `key`, `back`, `wait_for`, `swipe`, `sleep`) runs in order, stops at the first failure and returns each step's result plus the compact screen at the end. A search that took 8-12 tool calls is now one.
- **`run_tests` / `test_result`**: run instrumented tests (`am instrument -r`) and get a short summary: passed, failed, ignored, each failure's message and top 8 stack lines, and a crash message if the run died. The full output is saved in `/share/android_dev/testruns`. The runner is found from the app's or test APK's package; `test_class` narrows it. It stops the UI helper first.
- **`install_apk` skips an unchanged APK**: if the device's installed copy has the same SHA-256, nothing is reinstalled (10-30 s saved over network adb, and the app keeps running). `force=True` reinstalls.
- `install_apk` accepts a path relative to the projects root (`hk-go/app/build/outputs/apk/debug/app-debug.apk`); before, a relative path was resolved against the add-on's working directory and failed.

## 0.3.3

- Compose buttons: the click and the enabled state sit on an unlabelled parent of the Text. A label now takes both from its nearest clickable parent, so `ui_dump` lists "Update" as `btn`, a disabled button's label shows `[off]`, and `tap_text` waits instead of tapping a disabled button.

## 0.3.2

Faster, cheaper screen reading for agents.

- **Fast screen reads.** A small helper app (`com.nicholastoo.uihelper`) is built on first use from source in the add-on (no Gradle), installed on the device and started on demand. It keeps one UiAutomation connection and serves the screen over `adb forward`: a read takes ~30 ms instead of the ~2 s a fresh `uiautomator dump` needs. Only the add-on can read it (random token per start, 127.0.0.1 only). It exits after 2 idle minutes; `adb_shell` commands with `am instrument` or `uiautomator`, Gradle `connected*` tasks and the new `ui_helper_stop` stop it first so tests get UiAutomation. If it can't start, reads fall back to `uiautomator dump`. Option `fast_screen_reads` turns it off.
- **`ui_dump` is a compact list by default:** one line per element (`x,y kind "label" #id [flags]`, x,y = tap point in device pixels), leaving out layout-only nodes, the keyboard and system bars. About 1k tokens instead of ~10k for the XML. `raw=True` returns the XML as before; `include_system=True` keeps the status bar.
- `screenshot(elements=True)` returns the picture and that list in one call; `max_size` (320-1600, default 1280) makes smaller previews.
- New `wait_for_text(text, gone=False)`: waits until text appears or disappears, checking several times a second, instead of fixed sleeps.
- `tap_text` uses the fast reads, so each try takes ~0.1 s instead of ~2 s.
- `logcat(crashes_only=True)` reads just the crash buffer.
- New `emulator_reset`: loads a network emulator's saved clean snapshot in ~15 s instead of a cold boot (the emulator's host must run the reset watcher, as 192.168.8.37:5555 does). App versions and data go back to when the snapshot was saved, and the reset is shared by every session using that emulator.
- Instructions no longer say there is no emulator: emulators elsewhere on the network work over adb like phones.

## 0.3.1

- New option `gradle_daemon_idle_minutes` (default 180, was a fixed 30). An idle Gradle daemon now stays warm for 3 hours, so a build after a break skips the cold start and JIT warm-up, which cost 20-60 s on the N100. It only uses memory that is idle anyway; lower it if RAM gets tight.

## 0.3.0

- **Build queue.** `gradle_run` and `pio_run` no longer fail with "already running" when another job holds the slot: the new job is queued (up to 5 waiting) and starts by itself when the ones ahead finish. The reply gives its `position` and the running job; `job_wait` and the job files work the same as before, and `job_status` shows the position while it waits. `job_cancel` also removes a queued job. `status` lists `queued_jobs`. The queue is in memory, so restarting the app drops waiting jobs.
- A job that finishes late can no longer free the slot while another job holds it.
- The app's own Gradle is now 9.9.0 (was 9.8.2), the same as Pantry. Keep projects on one Gradle version so they share a warm daemon instead of starting a cold one when you switch. It downloads once (checksum verified) on the first start after updating.

## 0.2.9

- `ccache` is installed for native (NDK/CMake) builds. A project that sets `-DCMAKE_C_COMPILER_LAUNCHER=ccache` and `-DCMAKE_CXX_COMPILER_LAUNCHER=ccache` now reuses compiled C/C++ between builds, so a library like llama.cpp is compiled once instead of on every fresh `.cxx` folder (Gradle or AGP upgrades, changed CMake arguments). The cache is in `/data/ccache`, capped at 5 GB and excluded from backups. Pantry turns it on with `-Ppantry.ccache=true`.

## 0.2.8

- `input_text` types 5 letters at a time with short pauses. One long burst of injected keys raced the on-screen keyboard's half-typed word in Compose text fields, which then dropped every letter after the first few ("Cheung Chau Ferry Pier" arrived as "Cheung C"). Real typing was never affected.

## 0.2.7

- `tap_text` now prefers an exact text match over a partial one, so "Not sure" taps the "Not sure" button rather than a chip that merely contains those words.

## 0.2.6

- Each build now writes `/share/android_dev/jobs/<job_id>.json` when it starts and when it ends (state, return code, times, last 40 log lines, secrets already redacted). An agent that mounts `/share` can wait for that file in the background instead of calling `job_status` over and over.
- `job_wait` now waits 45 s by default: some clients give up on a tool call after about a minute, so longer waits failed instead of returning.
- New `tap_text` tool: taps the element whose text or description matches, waiting until it appears and is enabled. No more working out pixel positions from scaled screenshots. It can also long-press.
- New `adb_push` tool: copies a file from `/share/android_dev/testdata` onto the device (only into `/data/local/tmp/` or `/sdcard/`), for test inputs such as GPS replay scripts.
- `screenshot` now gives the device size and the scale between the preview and the device, for when `tap` with coordinates is still needed.

## 0.2.5

- New `job_wait` tool: waits for a build to finish and returns straight away when it does (up to 290 s per call), so agents no longer guess how long to wait between `job_status` checks.
- The Gradle daemon now stays warm for 30 minutes between builds (was 10), so builds started a little apart skip the daemon start-up.

## 0.2.4

- New `adb_pull` tool: copies a file off the device into `/share/android_dev/pulls`. With `package` it reads a debuggable app's private files through run-as (e.g. `files/debug.log`), so test logs and app data no longer need a shell workaround.

## 0.2.3

- Dependency updates: anyio 4.16.0, pydantic 2.14.3, pydantic-core 2.50.4, sse-starlette 3.7.0, click 8.5.1, typing-inspection 0.4.5.

## 0.2.2

- Security: pillow 13.0.0 (was 12.1.1), which fixes known vulnerabilities.

## 0.2.1
- Documented ESP32 builds in full for other agents: absolute paths, targets, reading errors and warnings, CI=1, artifacts, and that flashing needs another route.

## 0.2.0
- ESP32 firmware builds with PlatformIO: pio_run, pio_artifacts.

## 0.1.1
- Tool failures now return the real reason instead of a bare error.
- The MCP server tells clients how to use it, and DOCS.md covers phones reached over Tailscale.

## 0.1.0
- Initial Android development MCP app.
