# Vibe for ServiceNow

![Vibe for ServiceNow logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/vibe_servicenow/logo.png)

A terminal in the Home Assistant sidebar running
[Mistral Vibe](https://github.com/mistralai/mistral-vibe), connected to your own
ServiceNow Personal Developer Instance (PDI). Ask it about records, tables and
scripts in plain language. It asks before it changes anything.

## Contents

- [Requirements](#requirements)
- [Setup](#setup)
- [Options](#options)
- [What Vibe can do](#what-vibe-can-do)
- [How it works](#how-it-works)
- [Privacy and security](#privacy-and-security)
- [Files](#files)
- [Troubleshooting](#troubleshooting)
- [Backups and removal](#backups-and-removal)
- [Installation](#installation)

## Requirements

- A ServiceNow PDI, free from <https://developer.servicenow.com>, and an account
  on it. This is usually `admin`.
- A Mistral API key: either a Le Chat Pro key from
  <https://chat.mistral.ai/code/extensions> or a console key.

## Setup

1. Open the app's **Configuration** tab and fill in the Mistral API key, the PDI
   URL (for example `https://dev12345.service-now.com`) and the ServiceNow
   username and password.
2. Start the app and open the **Log** tab. A read-only connection check runs at
   every start, and its lines begin with `[sn-check]`.
3. Open **Vibe ServiceNow** in the sidebar.

## Options

| Option | Default | Description |
|---|---|---|
| `mistral_api_key` | _(blank)_ | Key for Mistral's models. |
| `servicenow_instance_url` | _(blank)_ | Address of your PDI. |
| `servicenow_username` | `admin` | Account used for every ServiceNow request, with basic authentication. |
| `servicenow_password` | _(blank)_ | Password for that account. |
| `read_only` | `false` | Hide every write tool, and refuse anything but reads. |
| `allow_delete` | `true` | When on, each delete asks first. When off, deletes are blocked. |
| `enable_local_tools` | `false` | Let Vibe run shell commands and edit files in the app. Read [Shell and file tools](#shell-and-file-tools) first. |
| `model` | _(blank)_ | Mistral model to use. Blank means Vibe's default. |
| `terminal_font_size` | `14` | Font size of the terminal (10-24). |

Restart the app after changing an option.

## What Vibe can do

| Kind | Tools | Approval |
|---|---|---|
| Read | `list_records`, `get_record`, `aggregate_records`, `list_ci`, `get_ci`, `get_ci_relationships`, `get_system_properties`, `get_current_user`, `get_table_schema`, `find_references`, `list_update_sets`, `get_update_set`, `list_update_set_changes` | Runs without asking |
| Write | `create_record`, `update_record`, `create_ci`, `update_ci`, `create_update_set`, `set_current_update_set` | Asks every time |
| Delete | `delete_record` | Asks every time, or blocked when `allow_delete` is off |

Vibe's auto-approve and smart-approve modes are switched off, so no mode can skip
those prompts.

Business rules, script includes and client scripts are records, so Vibe edits
them with `create_record` and `update_record`. It cannot run background scripts
or call Scripted REST endpoints. Its web search and web page tools are always off.

### Shell and file tools

These are off by default. With them on, Vibe could read the ServiceNow
credentials from the app options and call the PDI directly, skipping the
approvals above. Turn on `enable_local_tools` only if you accept that.

## How it works

1. The sidebar panel opens a web terminal running Vibe, which talks to Mistral's
   models with your API key.
2. When you ask about the PDI, Vibe starts a local bridge,
   **mcp-server-servicenow**.
3. The bridge turns each tool call into a ServiceNow REST request, signed in with
   your PDI account.
4. The PDI's answer goes back to Vibe, and from there to Mistral's models.

## Privacy and security

- **What leaves your network:** your questions, and the records Vibe reads to
  answer them, are sent to Mistral. Don't point the app at an instance holding
  data you can't share with them.
- **Home Assistant:** the app has no access to the Home Assistant API, and only
  its own config folder is mounted.
- **Mistral key:** passed to Vibe as an environment variable. The bridge does not
  inherit it.
- **ServiceNow credentials:** read from the app options by the bridge as it
  starts. They are not in Vibe's configuration or environment.

## Files

These are in the app's config folder, `/addon_configs/<id>_vibe_servicenow/`,
which you can reach with the File editor or Samba:

- `AGENTS.md` holds your instructions for Vibe. It is created on first start, and
  your edits are kept.
- `audit.jsonl` has one line for each tool call, with tool and field names but not
  values.

Vibe's history and sessions are in the app's private `/data` folder. Its
`config.toml` is generated from the options at every start, so edits to it are
lost.

## Troubleshooting

**The log says the PDI check failed.** PDIs go to sleep when unused. Wake yours at
<https://developer.servicenow.com>, then run `sn-check` in the terminal. If it is
awake, check the URL, username and password.

**Vibe can't reach Mistral, or rejects the key.** Check `mistral_api_key`. The log
warns at start if it is blank.

**The terminal says Vibe exited.** Type `vibe` to start it again.

**Vibe says it can't write or delete.** Check `read_only` and `allow_delete`.

## Backups and removal

The app's backups hold its options, Vibe's history and the config folder. The options
include your Mistral key and ServiceNow password, so keep backups somewhere safe.

Uninstalling the app deletes its options and Vibe's history. Home Assistant asks whether to
delete the config folder as well. Nothing on the PDI is changed.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add
this repository to Home Assistant, then install **Vibe for ServiceNow** from the
app store.
