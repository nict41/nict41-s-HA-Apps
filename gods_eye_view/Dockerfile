ARG BUILD_FROM=ghcr.io/home-assistant/base:3.23
FROM ${BUILD_FROM}

# God's Eye View has no release artefact and no published image, so the source
# is fetched at a pinned commit and its dependencies are installed here. Bump
# GEV_COMMIT (in build.yaml) to move to a newer upstream revision.
ARG GEV_COMMIT=72eb3fdc739991a1286b7f1251de908e9744bb2a

ENV GEV_HOME=/opt/gods-eye-view \
    PUPPETEER_SKIP_DOWNLOAD=1 \
    NPM_CONFIG_UPDATE_NOTIFIER=false \
    NPM_CONFIG_FUND=false \
    NPM_CONFIG_AUDIT=false

# Alpine 3.23 ships Node 24.18, which satisfies the app's
# ">=24.14.0 <25 || >=26 <27" engine range — and 24.14 is also the floor for
# reading the bundled data packs as JSON, which upstream now relies on.
# nginx must carry http_sub_module: the ingress shim is injected into
# index.html with sub_filter, so a build without it would fail at runtime.
# Pick up security fixes the distribution has published since the base image was built.
RUN apk upgrade --no-cache && apk add --no-cache nodejs npm nginx \
    && node --version \
    && nginx -V 2>&1 | grep -q -- '--with-http_sub_module'

RUN mkdir -p "${GEV_HOME}" \
    && wget -qO- "https://codeload.github.com/bilawalsidhu/gods-eye-view/tar.gz/${GEV_COMMIT}" \
        | tar -xz --strip-components=1 -C "${GEV_HOME}" \
    && cd "${GEV_HOME}" \
    && npm ci --loglevel=error \
    # Upstream's lockfile pins releases of these with known vulnerabilities; override them.
    # esbuild stays at Vite 6's own 0.25: 0.27 and 0.28 can't compile Cesium for Vite's
    # default browser targets, which check-server.mjs below would catch.
    && npm install --no-save --loglevel=error vite@6.4.6 ws@8.23.4 dompurify@3.5.2

# Pre-bundle Cesium and friends now rather than on the first page load, which
# would otherwise run esbuild over ~200 MB of dependencies while the user is
# waiting. Non-fatal: a miss here only costs that one-time wait.
RUN cd "${GEV_HOME}" \
    && (node node_modules/vite/bin/vite.js optimize --force || \
        echo "Dependency pre-bundle skipped; it will run on first page load")

COPY rootfs /

# The Home Assistant Vite config has to sit inside the checkout: it imports
# upstream's own config relatively and resolves vite from the app's
# node_modules. Then prove the wiring, because every way it can break leaves
# the add-on dead on arrival: upstream's config must be where the wrapper
# expects, the CLI flag that selects the wrapper must still exist (it is
# `--config`; `configFile` is the JS API's name and aborts Vite), and the
# resolved config must actually carry the replaced plugin.
RUN test -f "${GEV_HOME}/vite.config.js" \
    && cp /opt/gev-ha/vite.config.ha.mjs "${GEV_HOME}/vite.config.ha.mjs" \
    && cd "${GEV_HOME}" \
    && node node_modules/vite/bin/vite.js --help | grep -q -- '-c, --config' \
    && node /opt/gev-ha/check-config.mjs "${GEV_HOME}/vite.config.ha.mjs"

# Vite compiles the app when the page is opened, so load the page once and
# follow its imports: a dependency that can't compile it fails the build here.
# The script runs from the checkout so that it imports the app's own Vite.
RUN cd "${GEV_HOME}" \
    && cp /opt/gev-ha/check-server.mjs check-server.mjs \
    && node check-server.mjs "${GEV_HOME}/vite.config.ha.mjs" \
    && rm check-server.mjs

RUN chmod a+x \
        /etc/s6-overlay/s6-rc.d/init-gev/run \
        /etc/s6-overlay/s6-rc.d/gev/run \
        /etc/s6-overlay/s6-rc.d/gev/finish \
        /etc/s6-overlay/s6-rc.d/nginx/run \
        /etc/s6-overlay/s6-rc.d/nginx/finish

WORKDIR ${GEV_HOME}

LABEL \
    org.opencontainers.image.title="God's Eye View" \
    org.opencontainers.image.description="Real-time intelligence console for planet Earth" \
    org.opencontainers.image.source="https://github.com/nict41/nict41-s-HA-Apps" \
    org.opencontainers.image.licenses="MIT"
