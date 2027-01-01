# Fixed releases of packages that Pingvin Share X 2.3.0 still ships with known
# vulnerabilities (axios 1.20.0, parse5 7.3.0). The two hast-util packages use
# parse5's internals, so they have to move to parse5 8 together with it.
# Remove this stage once the image below carries these versions or newer.
FROM node:26-alpine AS fixed-packages
WORKDIR /fix
RUN echo '{"private":true}' > package.json \
    && npm install --ignore-scripts --no-audit --no-fund --install-strategy=nested \
        axios@1.21.1 parse5@8.1.1 hast-util-raw@9.2.2 hast-util-from-html@2.1.0 \
    # Their other dependencies are unchanged, so they keep using the app's copies.
    && rm -rf node_modules/hast-util-raw/node_modules node_modules/hast-util-from-html/node_modules

FROM smp46/pingvin-share-x:v2.3.0

ARG BASHIO_VERSION="0.19.0"

# Pingvin Share X's own image is Alpine-based and doesn't ship bash, so
# bashio (needed to read this add-on's options.json) is vendored from
# source, same as the WordPress app in this repository.
# Pick up security fixes the distribution has published since the base image was built.
RUN set -eu; \
    apk upgrade --no-cache; \
    apk add --no-cache bash curl ca-certificates jq; \
    curl -L -f -s -o /tmp/bashio.tar.gz \
        "https://github.com/hassio-addons/bashio/archive/v${BASHIO_VERSION}.tar.gz"; \
    mkdir -p /usr/src/bashio; \
    tar zxf /tmp/bashio.tar.gz --strip-components=1 -C /usr/src/bashio; \
    mv /usr/src/bashio/lib /usr/lib/bashio; \
    ln -s /usr/lib/bashio/bashio /usr/bin/bashio; \
    rm -rf /usr/src/bashio /tmp/bashio.tar.gz

# Swap in the fixed packages, then check that the web server's own code can load
# them, that text after the last tag survives, and that the input that used to
# crash parse5 no longer does.
RUN cd /opt/app/frontend/node_modules \
    && rm -rf axios parse5 hast-util-raw hast-util-from-html
COPY --from=fixed-packages /fix/node_modules/ /opt/app/frontend/node_modules/
RUN cd /opt/app/frontend \
    && node --input-type=module -e " \
        import axios from 'axios'; \
        import {raw} from 'hast-util-raw'; \
        import {fromHtml} from 'hast-util-from-html'; \
        const out = JSON.stringify(raw({type: 'root', children: [{type: 'raw', value: '<p>\uDC00\uDC00 un<i>closed'}]})); \
        if (!out.includes('closed') || !fromHtml('<p>x</p>') || axios.VERSION !== '1.21.1') throw new Error(out); \
        console.log('Replaced packages OK')"

# Always run as root inside the container - Home Assistant add-ons don't
# have the host-side "which uid owns my bind mounts" problem that PUID/PGID
# exists to solve (Supervisor already owns /data), and it keeps the
# upstream image's own user-creation step (scripts/docker/create-user.sh,
# still the ENTRYPOINT) a no-op.
ENV PUID=0
ENV PGID=0

COPY run.sh /run.sh
RUN chmod a+x /run.sh

# The base image's ENTRYPOINT (create-user.sh) is kept so PUID/PGID handling
# still runs; it execs this CMD as its "$@" once done.
CMD [ "/run.sh" ]
