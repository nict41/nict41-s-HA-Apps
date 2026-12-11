ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-debian:trixie
FROM ${BUILD_FROM}

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    TERM=xterm-256color \
    PYTHONUNBUFFERED=1

# Debian rather than Alpine: Vibe 2.25.1 and later ship a glibc-only native module.
# Pick up security fixes the distribution has published since the base image was built.
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3 python3-venv ca-certificates curl jq tmux git less nano nginx \
    && rm -rf /var/lib/apt/lists/*

# ttyd static binary, checksum-pinned (same pins as the Claude Code app).
ARG BUILD_ARCH
RUN case "${BUILD_ARCH}" in \
        amd64)   TTYD_ARCH="x86_64";  TTYD_SHA256="8a217c968aba172e0dbf3f34447218dc015bc4d5e59bf51db2f2cd12b7be4f55" ;; \
        aarch64) TTYD_ARCH="aarch64"; TTYD_SHA256="b38acadd89d1d396a0f5649aa52c539edbad07f4bc7348b27b4f4b7219dd4165" ;; \
        *) echo "Unsupported arch: ${BUILD_ARCH}" && exit 1 ;; \
    esac && \
    curl -fsSL "https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd.${TTYD_ARCH}" -o /usr/bin/ttyd && \
    echo "${TTYD_SHA256}  /usr/bin/ttyd" | sha256sum -c - && \
    chmod +x /usr/bin/ttyd

# Vibe and the ServiceNow bridge in separate virtualenvs: Vibe pins every
# dependency exactly, so sharing one environment would fight the bridge's ranges.
COPY app/requirements-vibe.txt app/requirements-sn-mcp.txt /tmp/
RUN python3 -m venv /opt/vibe && /opt/vibe/bin/pip install --no-cache-dir -r /tmp/requirements-vibe.txt \
    && python3 -m venv /opt/sn-mcp && /opt/sn-mcp/bin/pip install --no-cache-dir -r /tmp/requirements-sn-mcp.txt \
    && ln -s /opt/vibe/bin/vibe /usr/local/bin/vibe \
    && /opt/vibe/bin/vibe --version \
    && /opt/sn-mcp/bin/mcp-server-servicenow --version \
    && rm /tmp/requirements-*.txt

COPY app /app
COPY rootfs /
RUN chmod a+x /etc/services.d/vibe/run /etc/services.d/nginx/run /usr/local/bin/sn-mcp /usr/local/bin/sn-check /usr/local/bin/vibe-session

WORKDIR /config
