# Tube Display: development notes

How the app works inside, for anyone changing it. To use the app, see [DOCS.md](DOCS.md).

## Pushing to the clock

- `GET http://<clock>/panel` says what the clock's firmware can do, and the app picks the
  best way it supports:
  - HA Tubes 2.3: `POST /panel?tube=N` with a raw RGB565 big-endian body (w*h*2 bytes, by
    default a full 135x240 tube). Tubes are 0 to 5, left to right.
  - HA Tubes 2.4: the same request with a QOI or JPEG body and `format=qoi` or
    `format=jpeg`. GIFs are uploaded with `POST /gif` and started with `POST /gif/play`.
  - HA Tubes 2.5: several tubes in one `POST /panel/batch`, which can also carry a
    transition for the clock to play. Flips need 2.6.
- The app keeps the last bytes sent per tube and only POSTs tubes whose
  bytes changed (hash), plus any tube in the clock's `panels_needed` bitmask
  (from `clock/<id>/volatile/state` over MQTT) — those are re-sent
  immediately, even if unchanged (e.g. after the screen saver).
- When a screen becomes active the app publishes `display=4` to
  `clock/<id>/set/display` (unless the clock's state already says `display: 4`),
  then sends all six tubes. When the rotation reaches `clock`, it publishes
  `display=0` and stops sending.
- HTTP `409` (not a panel tube) → re-publish `display=4` once and retry.
  `503` / connection errors → retry with backoff capped at ~10 s. The clock
  takes one upload at a time, so requests are never sent in parallel.
- **While the clock updates its firmware** (it reports `in_progress` on
  `clock/<id>/ota/state`) the app sends nothing at all and publishes no display
  commands. When the update ends, or the clock comes back online after
  restarting, it sends the current screen again. There's no need to stop the app.
- **When the clock can't be reached** (switched off, Wi-Fi down) the app stops
  trying every tube and only checks `GET /panel` every 5, 10, 20, 40 and then
  60 seconds. As soon as the clock answers, or reports *online* on
  `clock/<id>/availability`, everything is sent again. The **Clock Online**
  entity shows which it is.

## The editor

The app registers an ingress panel **Tube Display** (`mdi:television-guide`)
in the Home Assistant sidebar. It is served by a second HTTP site on
`0.0.0.0:8099` (not published in `ports:`) that only accepts requests coming
from the ingress proxy (`172.30.32.2`); anything else gets `403`. Ingress
itself requires the HA login. The page uses only relative URLs, so it works
under the `X-Ingress-Path` prefix HA serves it at.

The editor edits the same screens file as the File editor — saves are written
atomically (temp file + rename) and the running rotation picks them up through
the existing file watcher. Saves go through a round-trip YAML load
(`ruamel.yaml`), so comments and layout survive; multi-line templates are
written as literal blocks (`|-`). If the file changed on disk since the page
loaded it, the save is refused with `409` and the page offers a Reload.

Editor API on the ingress site (all paths relative to the ingress prefix):

| Endpoint | Description |
|---|---|
| `GET api/config` | `{"yaml", "data", "mtime", "errors", "warnings", "is_example"}` — the file text, its parsed form, mtime, validation errors, unknown-field warnings, and whether the file is still the untouched example. |
| `POST api/validate` | Body `{"data": {...}}` → `{"errors": [...], "warnings": [...]}` (same validation as the loader). |
| `POST api/preview` | Body `{"screen": {...}, "tube": optional int}` → PNG of the 810x240 strip (or one 135x240 tube), rendered with the real pipeline and live HA states. Does not touch the clock or the file. For a `custom` tube the `X-Item-Boxes` header lists each item's box `[x0, y0, x1, y1]`. |
| `POST api/source_image` | Body `{"source": "..."}` → PNG of that picture (upright, at most 1620 pixels a side), used to show it while it is placed. |
| `POST api/template` | Body `{"template": "..."}` → `{"result": "..."}` or `{"error": "..."}` (live HA template render). |
| `GET api/entities?q=<text>` | Up to 50 matching `[{"entity_id","name","state","unit","device_class","domain"}]` from the Supervisor core API `GET /states` (cached ~10 s). |
| `GET api/gallery` | `{"templates": [{id, name, description, inputs}]}` — the ready-made screens (no screen bodies). |
| `POST api/gallery/build` | Body `{"id", "values": {key: entity_id}, "name"?}` → `{"name", "screen"}` — the built screen with every `[[key]]` replaced; 400 on a missing/invalid input. Not saved; name clashes get " 2", " 3"…. |
| `POST api/gallery/preview` | Body `{"id", "values"?}` → PNG of the built screen (missing inputs are filled with `domain.example` placeholders, so a template previews before its inputs are chosen). |
| `POST api/export` | Body `{"name", "screen"}` → `{"yaml"}` — the screen as it would appear under `screens:` (ruamel, same style as the saver: literal blocks for multi-line, quoted times). |
| `POST api/import` | Body `{"yaml"}` → `{"screens": {name: screen}, "errors": [...]}` — accepts `name: {...}` mappings or a whole `screens:` file; each screen is checked with the real parser; existing names get " 2", " 3"…. |
| `GET api/suggest` | `{"suggestions": [{id, name, values, why}]}` — gallery templates fillable automatically from HA's `GET /states` (the setup wizard's step 2). 503 without an HA client. |
| `POST api/save` | Body `{"data": {...}, "mtime": <from api/config>}` — 409 if the file changed on disk, 400 with errors if invalid; otherwise round-trip update and atomic write. Returns the new mtime. |
| `POST api/save_yaml` | Body `{"yaml": "...", "mtime": ...}` — raw-YAML tab; must parse and validate, then written as is. |
| `GET api/icons?q=<text>` | Up to 60 `mdi:` icon names containing the text, those starting with it first. |
| `GET api/images` / `POST api/images` | List the picture library / upload one (multipart field `file`; .png .jpg .gif .webp .bmp, ≤10 MB, checked with Pillow, saved under a safe ASCII name, never overwriting). |
| `GET api/images/<name>` / `DELETE api/images/<name>` | One picture / delete it. |
| `GET api/rotation` / `POST api/rotation` | `{"enabled": bool}`, optional `clock` — read or set *Cycle automatically*. |
| `GET api/fonts` / `POST api/fonts` | List the fonts / upload one (multipart field `file`; .ttf or .otf, up to 3 MB). |
| `GET api/fonts/<name>` / `DELETE api/fonts/<name>` | One uploaded font / delete it. |
| `GET api/font_preview?font=<id>&text=<text>&size=<n>` | PNG of a sample in that font. |
| `GET api/history` | The earlier versions of the screens file. |
| `GET api/history/<id>` / `POST api/history/<id>/restore` | One version / put it back. |
| `GET api/clocks` / `GET api/status` | The configured clocks / the live state of each. |
| `POST api/mirror` / `DELETE api/mirror` | Show the screen being edited on a clock (120 seconds unless `seconds` is given, up to 600) / stop. `POST api/mirror/end` also stops it. |

## Tests

They need no network and no real clock. Tests that need Pillow or the Material Design
Icons font are skipped when it isn't there.

```bash
cd tube_display/app
pip install --break-system-packages -r requirements-dev.txt   # if needed
python3 -m pytest -q
```
