# Vibe for ServiceNow

![Vibe for ServiceNow logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/vibe_servicenow/logo.png)

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

[Mistral Vibe](https://github.com/mistralai/mistral-vibe) in a Home Assistant sidebar terminal, wired to your ServiceNow Personal Developer Instance (PDI) through [mcp-server-servicenow](https://github.com/jschuller/mcp-server-servicenow).

Ask Vibe to look at or change something on the PDI. It works through the Table API, CMDB, update sets and table schemas.

## Features

- Reads run without asking; every write asks first
- Optional read-only mode, and a separate switch that blocks deletes
- Vibe's own shell and file tools are off by default, so it can't go around the approvals
- An audit log of every tool call, with field names but not values
- No access to Home Assistant itself

> [!NOTE]
> Needs a Mistral API key and a ServiceNow PDI. It is meant for developer instances, not production.

## Documentation

Setup, options and troubleshooting are in the app's **Documentation** tab in Home Assistant, or in [DOCS.md](DOCS.md).

[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
