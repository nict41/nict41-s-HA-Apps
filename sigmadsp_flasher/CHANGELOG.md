# Changelog

## 0.1.1

- Security: the app now installs Alpine's latest security updates when it is built, instead of keeping the versions that came with the base image.

## 0.1.0

Initial release.

- Flash, verify, back up and restore an ADAU145x boot EEPROM
- Three transports: `mock` (no hardware), `ftdi` (FT232H), `linux_i2c`
- Ingress UI with probe, hex dump, dry run and progress
- HTTP API with `confirm` and `allow_write` guards
- Publishes `sensor.sigmadsp_flasher` to Home Assistant
