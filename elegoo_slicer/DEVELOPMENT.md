# ElegooSlicer: development notes

How the app is put together, for anyone changing it. To use the app, see
[DOCS.md](DOCS.md).

## Updating ElegooSlicer

Upstream ships Linux as an AppImage only. Set `ELEGOO_VERSION` in `build.yaml` to move to
a newer release. The build fails if the new version needs a library that isn't
installed; see [How the dependencies were chosen](#how-the-dependencies-were-chosen).

## How the sidebar works

Worth knowing, because it is unusual. The Kasm web client builds its websocket
URL from the page's **origin**, not from the page's location:

```js
url += '://' + host;
if (port) { url += ':' + port; }
url += '/' + path;          // `path` defaults to "websockify"
```

Behind ingress the panel lives at `/api/hassio_ingress/<token>/`, so that
resolves to `ws://your-home-assistant/websockify` — Home Assistant's own root,
which has no such endpoint. The socket never opens, the client discards its
connection object, and its keep-alive timer then fails with
`Cannot read properties of undefined (reading 'lastActiveAt')`. That error is
the symptom; the unreachable socket is the cause.

The client does accept an explicit path via its query string. That is how the
base image supports reverse-proxy subfolders, but it expects a value fixed at
build time and an ingress token is neither fixed nor knowable in advance. So
the app runs its own listener on 8099 for ingress, which injects the right
path per request from the `X-Ingress-Path` header and proxies the socket
through. The base image's own listener on 3000 is untouched and still serves
direct access.

## How the dependencies were chosen

Worth recording, because it is the part most likely to break on an upstream
bump. The AppImage bundles ten shared libraries and links against thirty-five
more that it expects from the system. Rather than guess at that list, it was
derived: every `DT_NEEDED` entry across the payload was read, the libraries the
bundle ships were subtracted, and each remaining soname was resolved to its
owning package through the Ubuntu `Contents` index.

Two results from that are worth keeping in mind:

- The binary needs **webkit2gtk-4.1 with libsoup 3**, not the 4.0/libsoup2.4
  generation. They are not interchangeable, and picking the older pair yields
  an image that builds cleanly and then fails to launch.
- It also requires **GLIBC_2.38 and GLIBCXX_3.4.32**. Ubuntu 22.04 ships glibc
  2.35 and libstdc++ 12 (GLIBCXX_3.4.30), so it cannot run this binary at all
  — and that is not something a package install can fix, since glibc is the
  floor the whole image stands on. Ubuntu 24.04 ships glibc 2.39 and
  libstdc++ 14, which is why this is built on `ubuntunoble` and why several
  package names below carry the `t64` suffix from that release's time_t
  transition (`libgtk-3-0t64`, `libglib2.0-0t64`, `libatk1.0-0t64`).

Both of those were found by the build gate rather than by reading, which is
the argument for having it.

The Dockerfile also runs `ldd` over the binary as a build step and fails the
build on any unresolved library, so a future version bump that needs something
new breaks visibly at build time rather than silently at first launch.

### A caveat on upstream's own checks

The AppImage's launcher appears to validate its own runtime — it checks for
host OpenGL and WebKitGTK 4.1 and prints a helpful error naming the packages to
install. That check does not work: `has_host_runtime_library()` declares
`local lib_name` and never assigns its argument, so it searches `ldconfig` for
a bare space, matches any line, and always concludes the library is present.
Running it on a machine with no webkit2gtk-4.1 installed passes without
complaint.

So a missing library will not produce upstream's tidy error message — it will
fail some less obvious way. That is why the build gate exists here rather than
trusting the app to report the problem itself.
