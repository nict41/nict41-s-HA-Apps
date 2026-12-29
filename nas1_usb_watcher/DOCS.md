# NAS1 USB Link Watcher

![NAS1 USB Link Watcher logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/nas1_usb_watcher/logo.png)

Watches the USB port of an external drive and publishes a Home Assistant
`binary_sensor` over MQTT. The sensor shows **Problem** whenever the drive's USB
data link drops, so you can see drops and recoveries, and be notified of them,
before they cause failed backups or missing files.

It is named after "NAS1", the drive it was written for, and that name is fixed in
the entity. It works with any USB device: set `usb_port` to the port yours uses.

## Contents

- [When it helps](#when-it-helps)
- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [The entity](#the-entity)
- [How it works](#how-it-works)
- [Troubleshooting](#troubleshooting)
- [Backups and removal](#backups-and-removal)
- [Installation](#installation)

## When it helps

Some USB enclosures lose their data connection for a moment while the drive stays
powered. The drive's own health (SMART) data looks normal, because the drive is
not at fault, and the first sign is often a broken network share. This app records
when each drop happened and when the link came back.

It is a monitor, not a fix, and it says nothing about the health of the disk
itself. Repeated drops usually mean the cable, connector or enclosure needs
replacing.

## Requirements

- The **Mosquitto broker** app and the MQTT integration.
- The USB device name of the port to watch. See
  [Finding the USB port](#finding-the-usb-port).

## Setup

1. On the app's **Info** tab, turn **Protection mode** off. Home Assistant needs this
   before it gives the app the hardware access described in [How it works](#how-it-works).
2. Set `usb_port` to your drive's port.
3. Start the app and open its **Log** tab. You should see it watching the port,
   publishing its MQTT discovery message, and reporting the link as connected:

   ```text
   Watching NAS1 USB port 2-1 (/sys/bus/usb/devices/2-1) every 5s.
   Published MQTT discovery config to homeassistant/binary_sensor/nas1_usb_link/config.
   NAS1 USB 2-1 is connected (as of ...).
   ```

4. In Home Assistant, check that **NAS1 USB Link** exists and shows **OK**.
5. To test it, make sure nothing is using the drive, then unplug it. The entity
   should change to **Problem** within the poll interval, and clear when you plug
   it back in.

Leave **Start on boot** on, so the app returns after a restart.

### Finding the USB port

The port is a folder name under `/sys/bus/usb/devices/` on the Home Assistant
host, such as `2-1`. To find yours, look at **Settings → System → Hardware → All
hardware** with the drive plugged in, and find its USB entry. The device path
contains the port name.

The name belongs to the physical socket, so it changes if you move the drive to
another one.

## Options

| Option | Default | Description |
|---|---|---|
| `usb_port` | `2-1` | USB device name of the port to watch. |
| `poll_interval` | `5` | Seconds between checks (1-300). Each check is very light, so short intervals are fine. |

The MQTT address, username and password come from the Supervisor, so there are none
to enter.

## The entity

| | |
|---|---|
| Entity | `binary_sensor.nas1_usb_watcher_nas1_usb_link`, shown as **NAS1 USB Link** |
| Device | **NAS1** |
| State | **Problem** (`on`) when the link is down, **OK** (`off`) when it is up |
| Attribute | `last_change`: when the link last changed, in UTC |

> [!NOTE]
> The entity keeps its last state while the app is stopped, so **OK** only means something
> while the app is running. Turn on **Watchdog** on the app's **Info** tab to have Home
> Assistant restart it if it stops unexpectedly.

### Example: notify when the link drops

Replace `notify.mobile_app_your_phone` with your own notify action:

```yaml
alias: USB drive link changed
triggers:
  - trigger: state
    entity_id: binary_sensor.nas1_usb_watcher_nas1_usb_link
    from: ["on", "off"]
    to: ["on", "off"]
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: USB drive
      message: >
        {{ 'The USB link dropped' if trigger.to_state.state == 'on'
           else 'The USB link is back' }}
        at {{ now().strftime('%H:%M') }}.
```

### MQTT topics

| Purpose | Topic | Payload (retained) |
|---|---|---|
| Discovery | `homeassistant/binary_sensor/nas1_usb_link/config` | Discovery JSON |
| State | `watcher/nas1_usb/state` | `connected` or `disconnected` |
| Attributes | `watcher/nas1_usb/attributes` | `{"last_change":"<UTC time>"}` |

## How it works

The app checks whether the folder `/sys/bus/usb/devices/<usb_port>` exists. It is
there while the device is connected and disappears when the link drops.

This only reads from the host, so the app needs `full_access` to see the host's USB
devices. It never writes to them, and needs no Docker API, helper container or host process access.

## Troubleshooting

**The app stops straight away and mentions the USB subsystem.** It can't see the
host's USB devices. It stops on purpose, rather than report a drive as disconnected
when it can't tell. Turn off **Protection mode** on the app's **Info** tab, which Home
Assistant needs before it gives an app full access, and start it again.

**The app stops and mentions MQTT.** No broker was available. Install and start the
Mosquitto broker app, then start this one again.

**The entity always shows Problem.** `usb_port` probably names an empty socket.
Check it as described in [Finding the USB port](#finding-the-usb-port).

**The link drops often.** Try another cable first, then another socket, ideally on the
computer itself rather than a hub. If it continues, suspect the enclosure.

## Backups and removal

The app stores nothing except its two options.

The entity stays in Home Assistant after you uninstall the app, because its discovery
message is kept by the MQTT broker. To remove it, open **Settings → Devices & services →
MQTT**, choose the **NAS1** device and delete it.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **NAS1 USB Link Watcher** from the app
store.
