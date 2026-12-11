# Changelog

## 0.1.1

- Security: the web terminal now answers only Home Assistant's ingress proxy. Before, any other app on the internal network could open it without logging in (and, after leaving Vibe, get a root shell that can read the PDI password). ttyd now listens on loopback only, behind an nginx gate that refuses everyone except the ingress proxy.

## 0.1.0

- First release: Mistral Vibe 3.2.3 in a web terminal, with mcp-server-servicenow 0.9.3 as a stdio MCP server for a ServiceNow PDI (basic auth).
- Read tools run without asking; create, update and update-set tools always ask; deletes ask or are blocked (`allow_delete`). Auto-approve and smart-approve are switched off.
- Vibe's shell and file tools are off by default (`enable_local_tools`).
- Read-only connection check at start and on demand (`sn-check`); JSON-lines audit log in the app's config folder.
