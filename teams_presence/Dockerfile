ARG BUILD_FROM=ghcr.io/home-assistant/base:3.23
FROM ${BUILD_FROM}

# Chromium on a virtual display (Xvfb), shown to you through noVNC in the
# sidebar so you can sign in once. Python reads your status over the
# browser's DevTools port (loopback only) and publishes it over MQTT.
RUN apk upgrade --no-cache \
    && apk add --no-cache \
        chromium \
        xvfb \
        x11vnc \
        novnc \
        font-dejavu \
        python3 \
        py3-aiohttp \
        py3-paho-mqtt \
    && adduser -D -h /home/teams -s /sbin/nologin teams \
    && mkdir -p -m 1777 /tmp/.X11-unix \
    && test -f /usr/share/novnc/vnc.html

COPY app /app
COPY rootfs /
RUN chmod a+x /etc/services.d/teams_presence/run

WORKDIR /app
ENV PYTHONUNBUFFERED=1
