# Vibe for ServiceNow

[Mistral Vibe](https://github.com/mistralai/mistral-vibe) in a Home Assistant sidebar terminal, wired to your ServiceNow Personal Developer Instance (PDI) through [mcp-server-servicenow](https://github.com/jschuller/mcp-server-servicenow).

Ask Vibe to look at or change something on the PDI. It calls the bridge's tools (Table API, CMDB, update sets, schema), which turn each call into a REST request to your instance and hand the JSON back.

See [DOCS.md](DOCS.md) for setup and the safety model.
