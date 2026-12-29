# God's Eye View: development notes

How the app connects upstream's server to Home Assistant, for anyone changing it. To
use the app, see [DOCS.md](DOCS.md).

## Why it runs a development server

The app runs upstream's Vite development server, not a production build. Every live-data
proxy (OpenSky, CelesTrak, CCTV, FIRMS, TomTom, Overpass, GBFS, adsb.lol and terrain) is
registered as development-server middleware, so a production build would lose them.

## Two ways in, one server

Home Assistant serves apps from `/api/hassio_ingress/<token>/`, so the app has
to build every URL with that prefix. Vite is started with the live ingress path
as its `--base`, an internal nginx normalises prefixed and unprefixed requests
so both entry points reach the same server, and a small injected script prefixes
the root-absolute URLs the app builds at runtime (`/api/...`, `/models/*.glb`).

Home Assistant proxies ingress with aiohttp
`params=request.query`, which parses the query string into a MultiDict and
re-encodes it. Valueless parameters do not survive that round trip:
`?import&url` — how Vite marks a `?url` asset import — arrives as
`?import=&url=`, and Vite then serves the raw file instead of the JS module
the browser is importing. nginx restores those markers before proxying.

Upstream also checks three things on its
cost-bearing routes — place search, voice, the AI HUD, Street Level — and a
request passed on as the client made it fails all three:

- **Forwarding headers.** `X-Forwarded-For`, `X-Real-IP`, `Via` and
  Cloudflare's `CF-Connecting-IP` among them, all read as proof a request came
  from somewhere else and answered with 403. They are cleared rather than just
  not set, so a tunnel that adds its own does not trip the gate either.
- **`Origin`.** It has to equal the authority the app works out from its own
  scheme and `Host`. The hop from nginx to the app is plain http, so a client
  on https could never match.
- **`Host`.** `HOST=0.0.0.0` does not mean "accept any `Host`", and the `.local`
  suffix is not accepted by default either, so a
  forwarded `homeassistant.local` is refused outright.

The ingress path's *shape* matters too. That path
is itself an `/api` path, and upstream added a catch-all so an unmatched API
route answers JSON rather than the page:

```js
server.middlewares.use('/api', () => 404 {"error":"Unknown API route"})
```

Because the app runs with the ingress path as its `--base`, every document,
module and asset request reaches the dev server under `/api/` — and middleware
a plugin registers runs ahead of Vite's own, so the catch-all answered all of
them before the prefix had been stripped. The whole app became that one error.
The app therefore starts the dev server against a wrapper config that
replaces that plugin with one which steps aside for anything under the base.
Real API calls reach it with the base already stripped, so they still get
upstream's JSON 404.

So nginx addresses the app as `127.0.0.1:4173`, with a matching `Origin`
and no forwarding headers. Nothing is given up by this: the app listens on
loopback inside the container and nginx is its only caller, so the `Host` it
sees was never a boundary here. The boundary is the two listeners — ingress
authenticated by Home Assistant, the published port with its optional login.

Two consequences worth knowing:

- Direct access on port 8037 serves the page at `/`, but its assets are fetched
  under the ingress-shaped path. That is expected, not a misconfiguration.
- If you reinstall the app, Home Assistant issues a new ingress token. The app
  picks it up on the next start.
