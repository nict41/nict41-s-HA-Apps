# Changelog

## 0.1.0

- First release: Mistral Vibe 3.2.3 in a web terminal, with mcp-server-servicenow 0.9.3 as a stdio MCP server for a ServiceNow PDI (basic auth).
- Read tools run without asking; create, update and update-set tools always ask; deletes ask or are blocked (`allow_delete`). Auto-approve and smart-approve are switched off.
- Vibe's shell and file tools are off by default (`enable_local_tools`).
- Read-only connection check at start and on demand (`sn-check`); JSON-lines audit log in the app's config folder.
