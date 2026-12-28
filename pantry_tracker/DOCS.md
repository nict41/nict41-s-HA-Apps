# Pantry Tracker

![Pantry Tracker logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/pantry_tracker/logo.png)

Scan a grocery barcode with your phone, take a photo of the use-by date, and get a
reminder before the food goes off. The app runs in the Home Assistant sidebar and is
designed for a phone.

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [Adding food](#adding-food)
- [Managing your pantry](#managing-your-pantry)
- [Notifications](#notifications)
- [Reading dates from photos](#reading-dates-from-photos)
- [Home Assistant entities](#home-assistant-entities)
- [Privacy and storage](#privacy-and-storage)
- [Troubleshooting](#troubleshooting)

## Requirements

- For live barcode scanning: Home Assistant opened over `https://`, for example
  through Nabu Casa or a reverse proxy. Browsers don't allow a live camera view over
  plain `http://`. Taking a photo of a barcode works either way.
- For notifications: the Home Assistant companion app, or any other `notify.*`
  service.
- Optional: a vision model you run yourself, such as `glm-ocr` in
  [Open WebUI](https://openwebui.com) or Ollama, as a second reader for use-by dates.

## Setup

1. Set the [options](#options) you want in the **Configuration** tab. None are
   required.
2. Start the app and open **Pantry Tracker** in the sidebar on your phone. It is only
   available there, not on a port of its own.
3. Open the **Scan** tab and add your first item.
4. If you set up notifications, open **Settings** in the app and tap **Send summary
   now** to test them.

## Options

| Option | Default | Description |
|---|---|---|
| `notify_service` | _(blank)_ | A Home Assistant `notify.*` service, such as `notify.mobile_app_your_phone`. Blank turns notifications off. |
| `notify_days_before` | `3` | How many days before the use-by date an item counts as expiring soon. |
| `notify_repeat_hours` | `24` | How often to repeat a reminder for an item that is still due. |
| `notify_hour` | `8` | Hour of the day to send the daily summary. |
| `vision_api_base` | _(blank)_ | Base URL of an OpenAI-compatible endpoint with a vision model, such as `http://192.168.1.50:8080/api`. Blank turns this reader off. |
| `vision_api_key` | _(blank)_ | Bearer token for that endpoint, if it needs one. |
| `vision_model` | `glm-ocr:latest` | Name of the vision model. |

To find your `notify_service`, open **Developer tools → Actions** and search for
"notify".

`notify_days_before`, `notify_repeat_hours` and `notify_hour` can also be changed in
the app's own **Settings** tab, without a restart. The others can only be set here.

## Adding food

1. **Scan the barcode.** Point the camera at it and it scans by itself. The name,
   brand, quantity, category and picture are filled in from
   [Open Food Facts](https://world.openfoodfacts.org) if it knows the product.
2. **Photograph the use-by date.** Line the date up in the frame and hold still, or
   press the shutter button. The date is read in the background, so you can carry on.
3. **Check the details** and tap **Add to pantry**.

Every field can be edited. If a barcode can't be read or isn't found, fill the form in
by hand, or tap **Enter manually** to skip scanning. If the camera can't run live, the
app uses your phone's camera to take a photo instead.

**Corrections are remembered.** Open Food Facts is written by volunteers, so details
are sometimes wrong. When you correct them, the app uses your version for that barcode
from then on. You can also take your own **Photo of product**.

**Storage location.** The app suggests the last place you chose when adding that
product, then one based on its category. It suggests the freezer only for products
described as frozen.

## Managing your pantry

The **Pantry** tab groups items under **Expired**, **Use soon**, **Later**, **Needs a
date** and **Freezer**. **Eat first** shows the items due within a week. You can search,
and filter by location or food group.

| Action | What it does |
|---|---|
| **Eaten**, **Binned** | Marks one unit as finished. You can undo it for a short time. |
| **Freeze** | Moves the item to the freezer, so it no longer has a due date. |
| **Defrost** | Moves it to the fridge and sets the use-by date to tomorrow. |
| **Opened** | Records when you opened it. |
| **Edit** | Changes any detail, or rescans the use-by date. |
| **View use-by photo** | Shows the photo, so you can compare it with the date. |
| **Delete** | Removes the item and its use-by photo. |

The app's **Settings** tab has the reminder settings, **Send summary now**, eaten and
binned totals for this month and last, the connection status and a JSON export of your
data.

## Notifications

One summary a day lists everything that is due, and repeats until you deal with it.
Tapping it opens the **Pantry** tab.

If a single item is due, the notification has buttons to mark it. For one that hasn't
expired yet, **Freeze** takes the place of **Binned**.

**Send summary now** says whether a summary was sent, nothing was due, sending failed or
notifications are not set up.

## Reading dates from photos

Two readers look at each photo: one that runs on your phone, and the vision model if you
have set one up. The app compares their results:

| Message | Meaning |
|---|---|
| **✓ Both readers agree** | Both found the same date. |
| **Check this date against the photo** | Only one reader found a date. |
| **Readings differ** | They found different dates. Choose the one on the packet. |
| **Couldn't read the date** | Neither found one. Use **Edit** to rescan or type it. |

If a reading is uncertain, tap a line of the recognised text to try it again, then
confirm the date.

- Dates such as `01/03/2027`, `01 03 27`, `010327` and `28 JAN 27` are understood, and
  batch codes are ignored.
- If no year is printed, the app uses the nearest upcoming date, or one up to 30 days
  ago.
- A date more than 180 days in the past is treated as a misread year.
- A date you type always wins over one read from a photo.

The first use downloads about 30 MB of text recognition files to your browser, which
keeps them for later.

## Home Assistant entities

Your pantry also appears as Home Assistant sensors, with nothing to set up.

- `sensor.pantry_tracker_summary` - state is the number of actively
  tracked items. Attributes include `expiring_soon`, `expired`, and
  `needs_date` and `frozen` counts, plus an `items` list with every active
  item's name, effective expiry date, printed date, location, count, days
  left, and status. A frozen item's expiry date is null.
- `sensor.pantry_tracker_<id>_<name>` - one entity per active item, state
  is its urgency bucket (`ok`, `expiring_soon`, `expired`, `unknown`, or `frozen`) -
  useful as an automation trigger for a specific item. The entity
  disappears once that item is consumed or deleted.

For example, to flash a light when something expires:

```yaml
alias: Flash a light when something in the pantry expires
triggers:
  - trigger: state
    entity_id: sensor.pantry_tracker_summary
    attribute: expired
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.attributes.expired > 0 }}"
actions:
  - action: light.turn_on
    target:
      entity_id: light.kitchen
    data:
      flash: short
```

These sensors disappear when Home Assistant restarts, and the app restores them within
five minutes.

## Privacy and storage

| What | Where it goes |
|---|---|
| Barcode number | Open Food Facts, the first time you scan a product |
| Use-by photo | The vision endpoint you set up, if any |
| Text recognised on your phone | This app only |

Your data stays in the app's own storage and is included in its backups:

- `/data/pantry.db`: your items
- `/data/photos/`: use-by photos. These are deleted with the item, or 30 days after it
  is finished.
- `/data/product_photos/` and `/data/product_images/`: product pictures. These are kept
  after an item is deleted, for the next time you scan it.

Uninstalling the app deletes all of it, so make a backup first if you want to keep
your list.

## Troubleshooting

**The live camera doesn't open.** Open Home Assistant over `https://`. If you already
do, check that your browser or the companion app is allowed to use the camera.

**A product isn't found.** Not every product is in Open Food Facts, especially shops'
own brands. Fill in the details once and they are remembered.

**No notifications arrive.** Use **Send summary now** and read the message it gives.
Restart the app after changing `notify_service`.

**The date is never read.** Settings shows whether the vision model is configured.
Retake the photo with the date filling the frame and no glare, or type the date in.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **Pantry Tracker** from the app store.
