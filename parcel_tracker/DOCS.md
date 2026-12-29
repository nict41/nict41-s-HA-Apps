# Parcel Tracker

![Parcel Tracker logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/parcel_tracker/logo.png)

Finds tracking numbers in your shipping emails and shows every parcel's status on one
dashboard in the Home Assistant sidebar. You don't need to copy tracking numbers by
hand.

## Contents

- [How it works](#how-it-works)
- [Setup](#setup)
- [Options](#options)
- [Live status](#live-status)
- [Using the dashboard](#using-the-dashboard)
- [Home Assistant entities](#home-assistant-entities)
- [Dashboard card](#dashboard-card)
- [Privacy and storage](#privacy-and-storage)
- [Troubleshooting](#troubleshooting)
- [Installation](#installation)

## How it works

1. **Finds.** The app reads recent emails over IMAP. Access is read-only: nothing is
   marked as read, moved or deleted.
2. **Sorts.** Numbers in emails from AliExpress, eBay, Amazon and Cainiao are tracked
   straight away, as are those from `trusted_senders`. Numbers found by matching a carrier's pattern (UPS, USPS, FedEx, DHL,
   Royal Mail, DPD, Evri, YunExpress and international post) wait under **Needs
   confirmation**, so nothing is tracked on a guess.
3. **Checks.** With a [tracking provider](#live-status) set up, the app looks up each
   number's carrier and status. A number the provider recognises is confirmed for you.
   One it never recognises is dismissed after a few days.
4. **Tidies.** Delivered parcels are archived after a few days.

Without a provider, parcels are still found and listed, with a link to Track123's
website instead of a live status.

## Setup

### 1. Choose how to connect your email

You can add several mailboxes, and mix both ways of connecting:

- **Directly.** Give the app IMAP details for the mailbox that receives your shipping
  emails. Use an app password, not your normal one. For Gmail, turn on IMAP under
  **Settings → Forwarding and POP/IMAP**, then create an
  [app password](https://myaccount.google.com/apppasswords). Outlook, iCloud and
  Fastmail have similar settings.
- **Through a separate mailbox.** If you'd rather not give the app access to your main
  mailbox, create one just for parcels, and forward shipping emails to it.

### 2. Fill in the options

Open the app's **Configuration** tab, add each account under **Mailboxes**, and set any
other [options](#options) you want. Then start the app.

### 3. Add a tracking provider (optional)

Add an API key for live status. See [Live status](#live-status).

### 4. Check it works

Open **Parcel Tracker** in the sidebar and click **Check mail now**.

## Options

Each entry under **Mailboxes** has these fields:

| Field | Default | Description |
|---|---|---|
| `host` | _(required)_ | IMAP server hostname, e.g. `imap.gmail.com`. |
| `port` | `993` | IMAP port. |
| `use_ssl` | `true` | Use IMAP over SSL. Turn off for STARTTLS. |
| `username` | _(required)_ | Mailbox login, usually the full email address. |
| `password` | _(required)_ | Mailbox password or app-specific password. |
| `folders` | `INBOX` | List of folders to scan - e.g. `INBOX` plus a "Shipping" label or filtered-into folder. Defaults to just `INBOX` when left blank. |

These apply to every mailbox:

| Option | Default | Description |
|---|---|---|
| `lookback_days` | `14` | How far back to scan emails on each check. |
| `poll_interval_minutes` | `30` | How often to check mail and refresh status. Dashboard actions (confirm, archive, delete, etc.) update Home Assistant sensors immediately regardless of this interval. |
| `auto_archive_after_days` | `14` | Auto-archive parcels this many days after delivery. `0` disables. |
| `dismiss_unconfirmed_after_days` | `3` | Auto-dismiss a candidate this many days after a tracking provider first checks it without ever confirming it's a real number. `0` disables. Only applies when a tracking provider is configured. |
| `provider_refresh_minutes` | `0` | Minimum minutes between tracking-provider refreshes of the same parcel on scheduled checks, to save provider quota when mail is checked often. **Check mail now** always refreshes everything. `0` refreshes on every check. |
| `trusted_senders` | _(blank)_ | Comma-separated extra sender domains to treat as high-confidence retailers. |
| `ignore_senders` | _(blank)_ | Comma-separated sender domains to skip entirely. |
| `allowed_senders` | _(blank)_ | Comma-separated sender domains to scan exclusively - everything else is excluded before it's even fetched, speeding up mail checks. Leave blank to scan every sender. |
| `seventeentrack_api_key` | _(blank)_ | Optional [17track](https://www.17track.net/en/api) API key for live status. |
| `track123_api_key` | _(blank)_ | Optional [Track123](https://www.track123.com/) API key for live status. |

Most of these can also be changed in the app's **Settings** page, without a restart. A
value set there is used instead of the one here. Mailboxes and API keys can only be set
here.

## Live status

You can use either provider, or both:

| Provider | Free allowance |
|---|---|
| [Track123](https://www.track123.com/) | 50 tracking numbers, renewed every month. The better choice for regular use. |
| [17track](https://www.17track.net/en/api) | 200 tracking numbers for a new account, once. After that you pay. |

Providers change their plans, so check their websites for current limits.

With both set up, new parcels use Track123 first, and 17track if Track123 isn't
available. Each parcel stays with the provider it started with.

**Saving your allowance.** Registering a number uses one credit, and later checks of it
don't. Track123's separate instant lookup uses a credit every time, so the app tries it
at most once a day for a number with no events, and gives up after a few attempts.
**Refresh from API** on a parcel ignores that limit for one check.

## Using the dashboard

| Section | What is in it |
|---|---|
| **Needs confirmation** | Possible tracking numbers. Confirm to track one, or dismiss it. |
| **In transit** | Parcels being tracked, with their latest status |
| **Delivered** | Delivered parcels, until they are archived |
| **Archived** | Archived and dismissed parcels, which you can delete |

Click a count at the top, or a section's heading, to collapse it. Click a parcel to see
its full tracking history, a link to track it on Track123's website, and when it was found.

You can do the following from a parcel's card or its **⋮** menu:

| Action | What it does |
|---|---|
| **View email** | Shows the original email. Scripts are blocked, and so are remote images until you allow them. |
| **Refresh from API** | Checks this parcel now. |
| **Reset** | Clears its status and moves it back to **Needs confirmation**. Use it if the carrier is wrong. |
| **View API diagnostics** | Shows the last request to the provider and its answer, with API keys removed. You can download it as JSON. |

Elsewhere on the page:

- **Add parcel** tracks a number that didn't come by email.
- **Check mail now** checks everything straight away.
- The **gear icon** opens Settings, for how often to check, which senders to include,
  and when to archive or dismiss parcels.
- **Data management** exports your parcels as JSON, or deletes everything. Deleting
  can't be undone.

## Home Assistant entities

Parcels also appear as Home Assistant sensors, with nothing to set up:

- `sensor.parcel_tracker_summary`: the number of parcels being tracked. Its attributes
  include the `pending_confirmation`, `in_transit` and `delivered` counts, and a
  `parcels` list with the details of each.
- `sensor.parcel_tracker_<tracking-number>`: one for each parcel. Its state is `pending`,
  `active`, `exception` or `delivered`. It goes away when the parcel is archived or
  dismissed.

For example, to be told when a particular parcel is delivered:

```yaml
alias: Notify when a parcel is delivered
triggers:
  - trigger: state
    entity_id: sensor.parcel_tracker_1z999aa10123456784
    to: "delivered"
actions:
  - action: notify.mobile_app_your_phone
    data:
      message: "Delivered: {{ trigger.to_state.attributes.description }}"
```

These sensors disappear when Home Assistant restarts, and come back at the next
scheduled check.

## Dashboard card

The app includes a card for your own dashboards. It shows the same sections and tracking
history, and is read-only.

### Install it

1. Go to **Settings → Dashboards → ⋮ → Resources → Add resource**.
2. Enter the URL `/local/parcel-tracker-card.js`, and choose **JavaScript module**. The
   app puts the file there when it starts, and keeps it up to date.
3. Edit a dashboard, add a **Manual** card, and enter:

   ```yaml
   type: custom:parcel-tracker-card
   title: Parcels
   api_base: "http://<home-assistant-ip>:8000"
   ```

`api_base` is only needed for tracking history and archived parcels. The list of current
parcels works without it, including when you are away from home. To use it, first give
port `8000` a number under **Network** in the app's configuration, as it is off by
default. It works on your home network, and browsers block it if you open Home Assistant
over `https://`.

> [!WARNING]
> Port `8000` has no login. Anyone on your network can open the whole dashboard there,
> including your parcels and the emails they came from. Leave it off unless you need it,
> and never forward it to the internet.

### If `/local/` doesn't work

You can load the card from the app's port instead, on your home network only. Turn the port
on as described above, then use
`http://<home-assistant-ip>:8000/static/parcel-tracker-card.js` as the resource URL, and
leave out `api_base`.

## Privacy and storage

- Your email is read directly by the app, over IMAP. Emails are not sent anywhere.
- Tracking numbers are sent to the providers you set up.
- Parcels and sync history are kept in `/data/parcels.db`, and are included in the app's
  backups. Uninstalling the app deletes them.

## Troubleshooting

**A parcel is missing.** Check that its email is within `lookback_days`, is in one of the
mailbox's `folders`, and that the sender isn't excluded by `ignore_senders` or
`allowed_senders`. You can also add the number by hand.

**A real parcel was dismissed.** The provider didn't recognise it in time. Add it again
by hand, or raise `dismiss_unconfirmed_after_days`.

**The carrier is wrong.** Use **Reset** on the parcel.

**A parcel's status never changes.** Open **View API diagnostics** to see what the
provider answered. You may have used up your allowance.

**Emails from a retailer always need confirmation.** Only the retailers' main domains are
recognised, such as `amazon.com`, `amazon.co.uk` and `ebay.de`. Add others, for example
`amazon.de`, to `trusted_senders`.

**The mailbox won't connect.** Check that IMAP is turned on, and that you used an app
password.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **Parcel Tracker** from the app store.
