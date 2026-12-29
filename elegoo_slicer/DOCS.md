# ElegooSlicer

![ElegooSlicer logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/elegoo_slicer/logo.png)

[ElegooSlicer](https://github.com/ELEGOO-3D/ElegooSlicer), Elegoo's fork of OrcaSlicer,
running as a desktop in your browser. Slice models and send jobs to your printers from
the Home Assistant sidebar, with nothing installed on the computer you're using.

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [Opening and saving files](#opening-and-saving-files)
- [Using it on a phone](#using-it-on-a-phone)
- [Direct access](#direct-access)
- [Slice API](#slice-api)
- [Your settings](#your-settings)
- [Troubleshooting](#troubleshooting)

## Requirements

- An `amd64` Home Assistant host. Elegoo doesn't publish an ARM version for Linux, so the
  app can't run on a Raspberry Pi or Home Assistant Green.
- Room for a large image: the slicer alone is over 400 MB unpacked.
- An Intel or AMD graphics chip is recommended. Without one the 3D view still works, but
  turning a large model is noticeably slower.

## Setup

1. Start the app and open **ElegooSlicer** in the sidebar. The first installation
   downloads and unpacks the slicer, so give it a few minutes.
2. Follow the slicer's own setup to choose your printer and filaments.
3. Add your printer by its IP address. Automatic discovery doesn't reach the app, but
   sending jobs does.

The app holds a full desktop session while it runs. If you only slice now and then, turn
off **Start on boot** and start it when you need it.

## Options

| Option | Default | Description |
|---|---|---|
| `web_username` | _(blank)_ | Username for [direct access](#direct-access). `elegoo` is used if you only set a password. |
| `web_password` | _(blank)_ | Password for direct access. **Blank means no login.** |
| `resolution` | `1440x900` | Starting desktop size. It mostly matters on phones and tablets, as a desktop browser resizes it. |
| `extra_folders` | _(none)_ | More folders to offer in the slicer's open and save dialogs. |
| `slice_api_token` | _(blank)_ | Token for the [slice API](#slice-api). Blank lets any app on this Home Assistant use it. |
| `printer_host` | _(blank)_ | IP address of the Centauri Carbon 2 the API prints on. |
| `printer_serial` | _(blank)_ | The printer's serial number (mainboard ID), as shown by the Elegoo integration. |
| `printer_access_code` | _(blank)_ | Access code from the printer's screen, under **Settings → Network**. |

The three printer options are only used by the API's [printer
routes](#printer-routes). The slicer's own printer list is separate.

## Opening and saving files

The slicer can use `/share` and `/media`, including any network storage or USB disk you
have added under **Settings → System → Storage**.

Each one is added to the shortcuts on the left of the open and save dialogs, under its
own name, so a share called NAS1 appears as **NAS1**. Use `extra_folders` to add
others. If you reorder or remove a shortcut in the dialog, it stays that way.

## Using it on a phone

It works for checking a slice or starting a print. Laying out a plate is awkward on a
small screen.

On a touch screen the whole desktop is shrunk to fit. To change that, open the control
bar with the tab on the left edge, then **Settings → Resize**:

| Mode | On a phone |
|---|---|
| **Local Scaling** | Shows the whole desktop, small. The default on touch screens. |
| **None** | Full size, with a pan button to move around. Best for reading. |
| **Remote Resizing** | Makes the desktop as small as the window, so some of the slicer's buttons end up off the screen. Best on a computer. |

Your choice is remembered in each browser.

**Zooming.** Pinching zooms the model, not the screen. To zoom the screen:

- **Home Assistant app on Android:** turn on **Settings → Companion App →
  Pinch-to-Zoom**.
- **Chrome on Android:** turn on **Settings → Accessibility → Force enable zoom**.
- **Anywhere else:** use the **None** mode and the pan button.

## Direct access

The sidebar needs no port or password, because Home Assistant has already checked who
you are. You can also open the desktop at its own address:

1. Set `web_password`.
2. Give port `3000` a number under **Configuration → Network**.

> [!WARNING]
> Set the password first. Anyone who reaches the desktop gets a file manager and a
> terminal inside the app, with access to `/share` and `/media`.

## Slice API

Slicing without the desktop: a small HTTP service on port **8100** runs the
slicer's command line with named presets and writes the G-code to `/share` or
`/media`. It is reachable only from Home Assistant and other apps, as
`http://beb500c8-elegoo-slicer:8100` (the hostname is on the app's Info
tab). The port is not published, so nothing on your LAN can reach it.

If `slice_api_token` is set, send it with every request as
`Authorization: Bearer <token>`. Requests without it get `401`.

| Request | Does |
|---|---|
| `GET /health` | Slicer and profile folders found, whether a slice is running |
| `GET /presets?type=machine\|process\|filament[&contains=text]` | Preset names, your own first |
| `GET /resolve?type=…&name=…` | One preset with everything it inherits merged in |
| `POST /slice` | [Slice a model](#slicing-a-model). One at a time; `409` while busy |

For example, to list your PLA presets from another app's terminal:

```sh
curl -H "Authorization: Bearer YOUR_TOKEN" \
  "http://beb500c8-elegoo-slicer:8100/presets?type=filament&contains=PLA"
```

### Slicing a model

Send `POST /slice` a JSON body like this:

```json
{
  "model": "/share/prints/part.stl",
  "machine": "My CC2 0.4 nozzle",
  "process": "0.20mm Strength @Elegoo CC2 0.4 nozzle",
  "filaments": ["My PLA"],
  "output": "/share/prints/part.gcode",
  "bed_type": "Textured PEI Plate",
  "colours": ["#000000"],
  "overrides": {"process": {"sparse_infill_density": "30%"}}
}
```

| Field | Required | Description |
|---|---|---|
| `model` | Yes | Path of the model, under `/share` or `/media`. |
| `machine`, `process` | Yes | Preset names, as `GET /presets` lists them. |
| `filaments` | Yes | One preset name per slot, in order. |
| `output` | No | Where to write the G-code. Defaults to the model's path, ending in `.gcode`. An existing file is replaced. |
| `bed_type` | No | The build plate, by the slicer's own name for it. |
| `colours` | No | One `#RRGGBB` colour per filament. |
| `overrides` | No | Settings to change for this slice, under `machine`, `process` or `filament`. |
| `arrange` | No | `true` centres the model on the bed. `false` keeps its own position. Default `true`. |
| `allow_rotations` | No | Let the slicer turn the model for a better fit. Default `false`. |
| `orient` | No | Let the slicer choose which way up the model prints. Default `false`. |
| `thumbnail` | No | Add a preview picture for the printer's screen. Default `true`. |

The reply comes when the slice finishes, so allow your client enough time: a slice may
take up to 30 minutes before the API gives up with `504`. Check `ok` in the reply. It also has
the G-code path (`gcode`), print time, filament weight and layer count (`stats`), and the
end of the slicer's log (`log_tail`), which explains a failure.

The working files of the last 10 slices stay in `/share/elegoo_slicer/jobs`.

### Presets

Your own presets are read from `/share/elegoo_slicer/profiles`
first (copy the GUI's `user` folder there, as is) and then from the desktop's
own user folder. Built-in presets come from the slicer itself. A preset you
save is a diff against the built-in one it inherits from, and the API merges
that whole chain into one complete file before slicing, so the command line
never quietly falls back to defaults for the settings a diff leaves out.

### Printer routes

With `printer_host`, `printer_serial` and `printer_access_code` set, the same
service uploads to and prints on a Centauri Carbon 2:

| Request | Does |
|---|---|
| `GET /printer/status` | State, temperatures, current job, CANVAS trays (loaded, type, colour) |
| `GET /printer/files` | Files on the printer's storage |
| `POST /printer/upload` | `{"gcode": "/share/.../part.gcode"}`; optional `name` for the file on the printer |
| `POST /printer/delete` | `{"filename": "part.gcode"}` |
| `POST /printer/home` | Home all axes (raises the bed into the camera's view); idle only, nozzle heater turned back off after |
| `POST /printer/print` | [Start a print](#starting-a-print) of a file already on the printer |

#### Starting a print

> [!CAUTION]
> This starts a real print. Make sure the build plate is clear and in place first.

```json
{"filename": "part.gcode", "confirm": true, "plate": "textured",
 "slot_map": [{"t": 0, "tray_id": 1}]}
```

`slot_map` says which CANVAS tray feeds each filament the file uses (`t` is
the slicer's filament index, starting at 0). `plate` is the side of the build plate in use,
`textured` or `smooth`. `confirm` must be `true`.
Timelapse and auto bed levelling are on unless `"timelapse": false` /
`"bed_leveling": false`. The print is refused unless the printer is idle, the
file is on it and every mapped tray is loaded, and the reply only comes once
the printer reports it is printing.

The printer serves only a few clients at once. A `503` saying it has no free
client slots clears within about a minute.

## Your settings

Printers, presets and dialog shortcuts are kept in the app's config folder,
`/addon_configs/<slug>_elegoo_slicer`. They survive restarts and updates, and are
included in the app's backups.

> [!IMPORTANT]
> When you uninstall the app, Home Assistant asks whether to delete its
> configuration folder too. Leave that off to keep your presets. You never need to
> uninstall the app to update it.

## Troubleshooting

**The 3D view is slow.** Look for this line in the log. If it says software rendering
instead, the app couldn't find a graphics chip.

```text
[elegoo] GPU node /dev/dri/renderD128 present — using hardware rendering
```

**A network share isn't in the file dialogs.** The log lists what was found, for example
`[elegoo]   file dialogs: added /media/NAS1`. If yours isn't there, check it is
connected under **Settings → System → Storage**, then restart the app.

**The slicer can't find the printer.** Add it by IP address.

**The slice API answers `409`.** Another slice is running, or the printer isn't idle. The
`error` in the reply says which. Try again when it finishes.

**The slice API answers `401`.** `slice_api_token` is set and the request didn't include it.

**The API can't find one of your presets.** The name must match exactly. `GET /presets`
lists the names it knows.

## Development

[DEVELOPMENT.md](https://github.com/nict41/nict41-s-HA-Apps/blob/main/elegoo_slicer/DEVELOPMENT.md) explains how the sidebar connection works, how the
app's libraries were chosen, and how to move to a newer slicer.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **ElegooSlicer** from the app store.
