# SigmaDSP Flasher

![SigmaDSP Flasher logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/sigmadsp_flasher/logo.png)

Reads, backs up and writes the self-boot EEPROM of an Analog Devices SigmaDSP board from
Home Assistant, using a USB adapter or the host's own I²C bus.

> [!IMPORTANT]
> Writing has not been confirmed on real hardware with a SigmaStudio export. Read
> [Getting an image out of SigmaStudio](#getting-an-image-out-of-sigmastudio), and keep
> the backup the app takes before each write.

## Setup

1. Install the app and open its **Configuration** tab before starting it. It starts with
   a simulated adapter and writing turned off, so it can't touch any hardware yet.
2. Set the EEPROM options from your board's schematic and the chip's datasheet.
3. Connect the board (see [Hardware](#hardware)), and set `adapter`.
4. Start the app, open its panel, and press **Probe**.
5. Take a backup, then do a dry run.
6. Turn on `allow_write` when you are ready to flash.

## Configuration

| Option | Default | Notes |
| --- | --- | --- |
| `adapter` | `mock` | `mock`, `ftdi` or `linux_i2c`. |
| `i2c_bus` | `/dev/i2c-1` | Used by `linux_i2c` only. |
| `ftdi_url` | `ftdi:///1` | Used by `ftdi` only. |
| `i2c_frequency` | `100000` | Hz. Leave at 100 kHz unless the wiring is short and clean. |
| `eeprom_address` | `0x50` | From the schematic. |
| `eeprom_size` | `65536` | Total bytes. A 24LC512 is 65536. |
| `eeprom_page_size` | `128` | From the datasheet — see the warning below. |
| `eeprom_addr_width` | `2` | 2 for 24LC32 and larger, 1 for 24C01–24C16. |
| `allow_write` | `false` | Must be on to write anything. |
| `log_level` | `info` | How much detail to log. |

**Page size matters.** Real EEPROMs wrap a write within the page rather than
carrying into the next one, so a page size set too large silently corrupts
the image — the write appears to succeed and verification then fails at the
first page boundary. Take the figure from the datasheet rather than guessing.

**Address width matters too.** Set it to 1 on a device that wants 2 and every
read lands at the wrong place.

## Hardware

### FT232H (recommended)

A plain FT232H breakout works with `pyftdi`. Wire `AD0` to SCL, `AD1` and
`AD2` together to SDA, and share a ground with the board. Pull-ups of
2.2–4.7 kΩ to 3V3 are usually already on the DSP board; add them if a probe
finds nothing.

Pass it through to the app by leaving `usb: true` in place (it is on by
default). If `ftdi:///1` does not find it, set `log_level: debug` and check
the app log, which lists what pyftdi can see.

### Host I²C

On a Pi wired directly to the programming header, set `adapter: linux_i2c`
and `i2c_bus` to whichever `/dev/i2c-N` the header is on. The device has to
exist on the host — if it does not, add it to the `devices:` list in
`config.yaml`.

### What is not supported

The ADI USBi (EVAL-ADUSB2EBZ, and the CY7C68013A clones flashed with ADI's
firmware) is a Cypress FX2 running a vendor protocol with no supported Linux
path. SigmaStudio will keep using it happily; this app cannot. If that is
your only dongle, an FT232H is a few pounds and is what this was written for.

## Getting an image out of SigmaStudio

In SigmaStudio, the self-boot path is the second IC in the project — in the
BDSP2.4uMAX demo it appears in the Link window as `IC 2 → E2Prom`. Build the
project, then use **Action → Link Compile Download** followed by the
self-boot export for that IC. Put the resulting file in
`/share/sigmadsp/images/`.

**Not yet verified:** which exact SigmaStudio export file constitutes the
self-boot EEPROM image has not been verified against hardware here. The
app treats a raw `.bin` (or Intel `.hex`) as the image and writes it
byte-for-byte from offset 0. If your export is a `TxBuffer_IC_n.dat`, that is
the *download* byte stream rather than a self-boot image — it carries the
control-port framing the DSP expects over I²C, not the header format the
self-boot ROM reads. Confirm which file you have before trusting a flash, and
keep the pre-flash backup.

A safe way to find out: back up the EEPROM from a board that already boots
correctly, and compare it against your export. If they match in structure,
you have the right file.

## Using it

The Ingress panel gives you, in order of how cautious they are:

1. **Probe** — does anything ACK at the configured address, and what are its
   first 16 bytes
2. **Hex dump** — the first 256 bytes, for eyeballing
3. **Back up EEPROM** — reads the whole device to
   `/share/sigmadsp/backups/eeprom-<timestamp>.bin`
4. **Dry run** — validates the image, takes a backup, writes nothing
5. **Flash** — backs up, writes, verifies

After a successful flash, **power cycle the board**. The self-boot ROM only
reads the EEPROM at power-up, so nothing changes until it does.

## API

Everything the UI does is available over HTTP, which is how an MCP client or
an automation would drive it. Paths are relative to the Ingress base URL.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/status` | Configuration, last result, whether a flash is running |
| `GET` | `/api/probe` | Does the device ACK |
| `GET` | `/api/dump?offset=&length=` | Hex dump, up to 4096 bytes |
| `GET` | `/api/images` | The image library, with sizes and SHA-256 |
| `POST` | `/api/images` | Upload an image (multipart) |
| `POST` | `/api/backup` | Dump the whole device to a backup file |
| `GET` | `/api/backups` | List backups |
| `POST` | `/api/flash` | Write an image |
| `POST` | `/api/restore` | Write a backup back |

`POST /api/flash` takes:

```json
{ "image": "fw.bin", "confirm": true, "dry_run": false,
  "backup": true, "verify": true }
```

`confirm` must be `true` for a real write, and `allow_write` must be on in the
app configuration. A dry run needs neither. The reply lists what happened
step by step, and on a verification failure it includes `mismatch_offset` —
the first byte that came back wrong.

## Home Assistant entity

`sensor.sigmadsp_flasher` carries the last result (`ok`, `verify_failed`,
`dry_run`, `error`) with the adapter, image name, EEPROM address and whether
writing is enabled as attributes. Publishing is best-effort: a missing
Supervisor token or an HA restart never fails a flash.

## Troubleshooting

**Probe finds nothing.** Wrong address, missing pull-ups, no shared ground,
or the dongle is not passed through. Check `/api/status` first to confirm
which adapter is actually in use — `mock` always probes successfully.

**Verification fails at a page boundary.** `eeprom_page_size` is too large.

**Verification fails at offset 0.** Usually the wrong `eeprom_addr_width`.

**The board will not boot after a flash.** Restore the backup the flash took,
power cycle, and confirm the board comes back. Then work out whether the image
was the right file (see the caveat above) before trying again.

## Files

```text
/share/sigmadsp/images/    image library (drop files here directly if you like)
/share/sigmadsp/backups/   EEPROM backups, newest first in the UI
```

Both survive app updates.

These are in Home Assistant's `share` folder, so they are not in the app's own
backups, and they stay when you uninstall the app.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **SigmaDSP Flasher** from the app store.
