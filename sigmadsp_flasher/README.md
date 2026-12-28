# SigmaDSP Flasher

![SigmaDSP Flasher logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/sigmadsp_flasher/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Writes a self-boot firmware image to the boot EEPROM of an ADAU145x SigmaDSP
(ADAU1450/1451/1452), so the board loads it at power-up and then runs
standalone on its own pots and switches.

It does one job. There is no runtime control of the DSP, no microcontroller
in the signal path, and nothing to keep running once the board has booted.

![The flasher page, showing the EEPROM details and the image to flash, here with the mock adapter](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/sigmadsp_flasher/docs/flasher.webp)

## What it does

- Probes the EEPROM and hex-dumps it, so you can tell whether you are talking
  to the right device before writing anything
- Backs up the current contents before every flash
- Writes an image, respecting the device's page size, with ACK-polling
  between pages
- Verifies by reading back and reports the first mismatching offset
- Restores a previous backup if a flash goes wrong
- Publishes `sensor.sigmadsp_flasher` so the last result is visible in Home
  Assistant and to anything driving it

## Safety

Writing is **disabled by default**. The app can probe, dump and back up
with `allow_write` off; it cannot write until you turn it on.

The API also requires `confirm: true` on every write, refuses an image larger
than the configured EEPROM, and serialises flashes so two cannot overlap.

## Hardware

Any of three transports:

| Adapter | Use for |
| --- | --- |
| `mock` | No hardware at all. The default, and a safe way to try the interface. |
| `ftdi` | A USB FT232H dongle via pyftdi. Recommended. |
| `linux_i2c` | The host's own bus, e.g. a Pi wired to the programming header. |

The ADI USBi (EVAL-ADUSB2EBZ) is **not** supported: it is a Cypress FX2 running
ADI's own firmware with no usable Linux driver path. If that is what you use
with SigmaStudio, you will want a separate dongle for this.

## Before first use

Check your board's schematic for the EEPROM's I²C address and capacity, and
confirm it is on the same header you are connecting to. The DSP sits on that
bus as well and must not be written to by mistake.

See [DOCS.md](DOCS.md) for setup, the API, and how to get an image out of
SigmaStudio.

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
