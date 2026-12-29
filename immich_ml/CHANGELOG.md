# Changelog

## v3.4.1-openvino

- Upstream image moved to ghcr.io/immich-app/immich-machine-learning:v3.4.1-openvino (was v3.4.0-openvino).
- Security: anyio 4.2.0 → 4.14.2 in the app's venv (CVE-2026-63374, CRITICAL, TLS certificate spoofing). Upstream main already uses 4.14.2; this patch goes once a release includes it.
- Security: the base image's system pip 26.2.1 → 26.3, whose vendored certifi (2026.10.23) drops the compromised emSign roots (GHSA-6q48-6c7w-9gw2, CRITICAL). The app's own certifi was already current.

## v3.4.0-openvino

- Security: move to ghcr.io/immich-app/immich-machine-learning:v3.4.0-openvino (was v3.3.1-openvino), and run `apt-get upgrade` at build time so OS packages pick up the security fixes Debian has published since the base image was built.

## v3.3.1-openvino

- **Vendored bashio moved from 0.17.5 to 0.19.0.** This app's version field
  is the upstream image tag, so a change that does not move that tag cannot
  bump the version and Supervisor will not offer it as an update. If
  v3.3.1-openvino is already installed, rebuild the app to pick it up — see
  *Applying repo changes that don't bump the version* in the docs.
- 0.18.0 renamed every `bashio::addon.*` function to `bashio::app.*` with no
  aliases left behind, which is the one way this bump could have bitten.
  This app uses none of them — only `bashio::config`, `bashio::log.*` and
  the exit constants, all still present at 0.19.0 and exercised against the
  0.19.0 library to confirm. 0.19.0 also enables `inherit_errexit`; the
  three `$(bashio::config ...)` calls here all return success, and the one
  other substitution already carries `|| echo 0`.

- Move to `ghcr.io/immich-app/immich-machine-learning:v3.3.1-openvino`,
  three minor releases on from v3.0.2.
- **Update your Immich server to 3.3.1 as well.** Immich expects every
  component to run the same version, and this add-on is a sidecar for a
  server it does not control. If the server stays on 3.0.2, update it
  first or hold this update — a mismatch is the one way this bump bites.
- Nothing in this add-on changed. Everything the startup script relies on
  still holds at 3.3.1: the `MACHINE_LEARNING_` env prefix with the
  `workers`, `model_ttl`, `worker_timeout` and `cache_folder` settings;
  `python -m immich_ml` as the command under the image's own tini
  entrypoint; port 3003 and the `/ping` endpoint the watchdog polls. The
  image is still Debian-based, so bashio still installs the same way.
- The model cache under `/data/model-cache` is kept. 3.3 can fetch
  different model revisions, so expect a one-off re-download on first run
  and a slow first request while it happens.

## v3.0.2-openvino

- Initial release. Runs `ghcr.io/immich-app/immich-machine-learning:v3.0.2-openvino`
  unmodified, with a thin startup script translating the `workers`,
  `model_ttl` and `worker_timeout` options into the image's own env vars,
  `/dev/dri` passed through for Intel iGPU acceleration, and the model
  cache persisted under this app's own `/data` storage.
- Fixed the iGPU never actually being used despite ONNX Runtime listing
  `OpenVINOExecutionProvider` first with no fallback warning
  (`/sys/class/drm/card0/gt_act_freq_mhz` stayed at `0` during inference).
  Added `video: true` and an explicit `/dev/dri/renderD128` device entry
  alongside the existing `/dev/dri` mapping - see [GPU
  access](DOCS.md#how-it-works). This is a config-only change (no new
  upstream tag), so it needs a reinstall rather than an update - see the
  README's install/update notes.
- The log now reports iGPU activity directly (`iGPU active: NNN MHz`
  whenever `/sys/class/drm/card0/gt_act_freq_mhz` is nonzero during a
  job), so you no longer need SSH or `docker exec` to check whether
  OpenVINO is genuinely using the GPU - see [Verifying OpenVINO is
  active](DOCS.md#checking-that-the-gpu-is-used). This is a `run.sh`
  change, so a plain **Rebuild** picks it up (no reinstall needed).
