# Vibe for ServiceNow

## How it works

1. The sidebar panel opens a web terminal running **Mistral Vibe**, which talks to Mistral's models with your Mistral API key.
2. When you ask about the PDI, Vibe starts the local bridge **mcp-server-servicenow** over stdio.
3. The bridge turns each tool call into a ServiceNow REST request (Table API and friends) signed in with your PDI account.
4. The PDI answers with JSON, which goes back to Vibe.

The app has no access to Home Assistant itself: no HA API, and only its own config folder is mounted.

## Setup

1. In **Configuration**, set:
   - **Mistral API key**: a Le Chat Pro key from <https://chat.mistral.ai/code/extensions> or a console key.
   - **PDI URL**: e.g. `https://dev12345.service-now.com`.
   - **ServiceNow username / password**: the PDI account (basic auth), usually `admin`.
2. Start the app and check the **Log** tab: a read-only connection check runs at every start.
   PDIs go to sleep when unused. If the check fails, wake the instance at <https://developer.servicenow.com> and run `sn-check` in the terminal.
3. Open **Vibe ServiceNow** in the sidebar.

## Tools and approvals

| Kind | Tools | Approval |
|---|---|---|
| Read | `list_records`, `get_record`, `aggregate_records`, `list_ci`, `get_ci`, `get_ci_relationships`, `get_system_properties`, `get_current_user`, `get_table_schema`, `find_references`, `list_update_sets`, `get_update_set`, `list_update_set_changes` | runs without asking |
| Write | `create_record`, `update_record`, `create_ci`, `update_ci`, `create_update_set`, `set_current_update_set` | asks every time |
| Delete | `delete_record` | asks every time, or blocked when **Allow deletes** is off |

Vibe's auto-approve and smart-approve modes are switched off, so no mode can skip those prompts.
**Read-only** hides every write tool and makes the bridge refuse anything but reads.

Scripts (business rules, script includes, client scripts) are records, so Vibe edits them with `create_record` / `update_record`. The bridge cannot run background scripts or call Scripted REST endpoints.

## Vibe's shell and file tools

Off by default. With them on, Vibe could read the bridge's credentials from the app options and call the PDI directly with `curl`, skipping the approvals above. Turn **Vibe shell and file tools** on only if you accept that.

## Files

In the app's config folder (`/addon_configs/<id>_vibe_servicenow/`, reachable from the File editor or Samba):

- `AGENTS.md`: your instructions for Vibe (created with sensible defaults on first start; your edits are kept).
- `audit.jsonl`: one JSON line per tool call (tool and field names, not values).

Vibe's own state (history, sessions) is in the app's private `/data` and is included in backups.
Vibe's `config.toml` is generated at every start from the options, so edits to it are lost.

## Secrets

- The Mistral key is passed to Vibe as an environment variable. MCP servers started by Vibe do not inherit it.
- The ServiceNow credentials are read from the app options by the bridge's launcher at the moment it starts; they are not in Vibe's config or environment.
