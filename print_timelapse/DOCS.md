# 3D Print Timelapse

![3D Print Timelapse logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/print_timelapse/logo.png)

Records a timelapse of each 3D print, one frame per percent of progress, and keeps the
finished GIFs in a gallery in the Home Assistant sidebar.

## Contents

- [Requirements](#requirements)
- [How it works](#how-it-works)
- [Setup](#setup)
- [Options](#options)
- [Copying GIFs to a network share](#copying-gifs-to-a-network-share)
- [The gallery](#the-gallery)
- [API](#api)
- [Troubleshooting](#troubleshooting)
- [Storage, backups and removal](#storage-backups-and-removal)
- [Installation](#installation)

## Requirements

- A printer in Home Assistant, with entities for its status and its progress in percent.
- A camera in Home Assistant that can see the print.
- Access to `configuration.yaml`, for example with the File editor app.

## How it works

Your automations tell the app what the printer is doing:

1. **Start:** a new job begins, under a name you choose (`job_id`).
2. **Frame:** each time the progress changes, the app downloads a snapshot from your
   camera.
3. **Finish:** the app builds a GIF from the job's frames and adds it to the gallery.

## Setup

The in-app **Help** page (the **?** icon in the gallery header) walks
through these steps with your own entity IDs filled in. The steps below do the same by
hand. Either way, you add the `rest_command:` block in step 3 yourself, because Home
Assistant only accepts it in YAML. The Help page can create the automations for you.

### 1. Find the app's internal hostname

Your automations reach the app by its hostname, which is shown on its **Info** tab. If
you installed it from this repository, it is always:

```text
beb500c8-print-timelapse
```

If you installed it from your own fork, the first part is different.

### 2. Give the snapshots an address

The app downloads each frame from a URL, because Home Assistant's `rest_command` can't send
it a file. The simplest way is to save the camera's snapshot in Home Assistant's `www`
folder, which Home Assistant serves without a login under `/local/`. For example,
`/config/www/print_progress.jpg` becomes:

```text
http://homeassistant:8123/local/print_progress.jpg
```

- If the `www` folder doesn't exist yet, create it and restart Home Assistant.
- Every frame can use the same file name, because the app keeps its own copy.
- Anyone who can reach your Home Assistant can open files under `/local/`, so your last
  snapshot can be seen without signing in.
- If Home Assistant itself uses HTTPS, this plain `http://` address won't work. Use an
  address that opens in a browser without a certificate warning.

### 3. Set up the `rest_command`s

Add the following to your `configuration.yaml` (replace the hostname if
yours differs from step 1, and `print_progress.jpg` with whatever filename
you save snapshots to):

```yaml
rest_command:
  timelapse_start:
    url: "http://beb500c8-print-timelapse:8099/start"
    method: POST
    payload: "job_id={{ job_id }}"
    content_type: "application/x-www-form-urlencoded"
  timelapse_frame:
    url: "http://beb500c8-print-timelapse:8099/frame"
    method: POST
    payload: "job_id={{ job_id }}&percent={{ percent }}&image_url=http://homeassistant:8123/local/print_progress.jpg"
    content_type: "application/x-www-form-urlencoded"
  timelapse_finish:
    url: "http://beb500c8-print-timelapse:8099/finish"
    method: POST
    payload: "job_id={{ job_id }}"
    content_type: "application/x-www-form-urlencoded"
```

Restart Home Assistant after adding this for the first time. Then call each action from an automation with `job_id` (and `percent`
for `timelapse_frame`) supplied as action data, e.g.
`rest_command.timelapse_start` with `data: {job_id: "{{ job_id }}"}`.

### 4. Wire up automations

The triggers depend on your printer's integration, but the pattern is always the same:
start when printing begins, add a frame each time the progress changes, and finish when the
print is done.

All three calls for a print must use the same `job_id`. The automations below use the
time the print status changed to `printing`, so you don't need a helper to store it. The
last one reads that time from `trigger.from_state`, because by then the status has
already changed to `completed`.

Change the entity IDs, and the `printing` and `completed` states, to match your printer:

```yaml
- alias: "Timelapse: start"
  triggers:
    - trigger: state
      entity_id: sensor.printer_print_status
      to: "printing"
  actions:
    - action: rest_command.timelapse_start
      data:
        job_id: "{{ trigger.to_state.last_changed.strftime('%Y%m%d_%H%M%S') }}"

- alias: "Timelapse: capture frame"
  triggers:
    - trigger: state
      entity_id: sensor.printer_print_progress
  conditions:
    - condition: state
      entity_id: sensor.printer_print_status
      state: "printing"
    - condition: template
      value_template: >-
        {{ trigger.to_state.state | int(0) != trigger.from_state.state | int(0) }}
  actions:
    - action: camera.snapshot
      target:
        entity_id: camera.printer
      data:
        filename: "/config/www/print_progress.jpg"
    - action: rest_command.timelapse_frame
      data:
        job_id: "{{ states.sensor.printer_print_status.last_changed.strftime('%Y%m%d_%H%M%S') }}"
        percent: "{{ trigger.to_state.state | int }}"

- alias: "Timelapse: finish"
  triggers:
    - trigger: state
      entity_id: sensor.printer_print_status
      to: "completed"
  actions:
    - action: rest_command.timelapse_finish
      data:
        job_id: "{{ trigger.from_state.last_changed.strftime('%Y%m%d_%H%M%S') }}"
```

If a print is paused and resumed, its status changes to `printing` again, so the rest is
saved as a second timelapse.

## Options

Set these in the app's **Configuration** tab or on its own **Settings** page, the gear in
the gallery. A value saved on the Settings page is used from the next finished timelapse,
without a restart, and replaces the one in the Configuration tab.

| Option | Default | Description |
|---|---|---|
| `cleanup_after_finish` | `true` | Delete a print's frames once its GIF is built. Turn it off to keep them; see below. |
| `gif_fps` | `8` | Frames per second (1-30). |
| `gif_width` | `480` | Width of the GIF in pixels (160-1920). The height follows. |
| `gif_export_path` | _(blank)_ | Folder under `/media` for a copy of every GIF. See [Copying GIFs to a network share](#copying-gifs-to-a-network-share). |

With `cleanup_after_finish` off, finished prints appear under **Kept frames** in the
gallery. Their frames use space until you delete them from the print's **⋮** menu. The
same menu can build the GIF again, for example after changing its size.

## Copying GIFs to a network share

GIFs are kept in the app's own storage. To have a copy on a NAS as well:

1. Add the share under **Settings → System → Storage → Add network storage**, with
   **Media** as its usage. It then appears as `/media/<share name>`.
2. Set `gif_export_path` to a folder on it, without `/media/`. For example:
   `nas1/3D print timelapses`.

## The gallery

The panel in your sidebar shows every finished GIF as a still picture. Press **play** to
animate one. Click the **Archive** heading to collapse the section.

While a print is being captured, **Capturing now** shows its latest frame and progress.
If a capture is stuck there, for example after a cancelled print, use its **⋮** menu to
delete it, or to finish it and keep the GIF. Neither touches finished GIFs. A capture with no new frames for two hours
is finished automatically, with `cancelled` in its name.

## API

| Method | Path | Form fields | What it does |
|---|---|---|---|
| POST | `/start` | `job_id` | Starts a job. An unfinished job with the same name is cleared. |
| POST | `/frame` | `job_id`, `percent` (0-100), `image_url` (`http://` or `https://`) | Adds a frame. A second frame for the same percent replaces the first. |
| POST | `/finish` | `job_id` | Builds the GIF. |
| GET | `/gifs` | | Lists the finished GIFs. |
| GET | `/jobs` | | Lists the captures in progress. |
| POST | `/jobs/delete` | `job_id` | Deletes a capture in progress. |

A `job_id` can have letters, digits, `_` and `-`, up to 128 characters.

`/finish` returns the GIF's name, and `exported_to`: where the copy was saved, or `null` if
copying is off or failed.

> [!WARNING]
> Port 8099 has no login, so it is off by default. If you turn it on in the app's **Network**
> settings, anyone on your network can open the gallery, change its settings and use the API.
> The sidebar and the automations above don't need it. If you installed the app before
> version 0.6.4 the port may still be on, so clear it there.

## Troubleshooting

**No GIF appears when a print finishes.** The three calls probably used different
`job_id`s. `/finish` answers `404` with `no frames found` if so. Open the automation's
trace in Home Assistant and compare them.

**`/frame` fails.** The app couldn't fetch the snapshot. Open the `image_url` in a
browser to check it.

**The action `rest_command.timelapse_start` doesn't exist.** Restart Home Assistant after
adding the `rest_command:` block for the first time.

**A GIF has `cancelled` in its name.** No frame arrived for two hours, so the app finished
it. The print was cancelled, or the finish automation didn't run.

**The copy in `/media` is missing.** Check the share is connected under **Settings →
System → Storage**. The app's log gives the reason.

## Storage, backups and removal

| Where | What |
|---|---|
| `/data/current/<job_id>/` | Frames of a print in progress, or kept after it finished |
| `/data/archive/` | Finished GIFs. The app never deletes them |
| `/media/<gif_export_path>/` | Your copies, if you set one up |

The first two are in the app's backups, and are deleted if you uninstall it. The copies in
`/media` stay. After uninstalling, also delete the automations and the `rest_command:`
block.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps)
to add this repository to Home Assistant, then install **3D Print
Timelapse** from the app store.
