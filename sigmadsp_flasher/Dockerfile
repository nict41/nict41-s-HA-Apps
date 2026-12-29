ARG BUILD_FROM
FROM ${BUILD_FROM}

ENV PYTHONUNBUFFERED=1

# libusb is what pyftdi talks to for the FT232H dongle; the rest is a plain
# Python runtime.
# Pick up security fixes the distribution has published since the base image was built.
RUN apk upgrade --no-cache && apk add --no-cache python3 py3-pip libusb

COPY app/requirements.txt /tmp/requirements.txt
RUN pip3 install --no-cache-dir --break-system-packages -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

COPY app /app
COPY rootfs /

RUN chmod a+x /etc/services.d/sigmadsp_flasher/run

WORKDIR /

LABEL \
  io.hass.name="SigmaDSP Flasher" \
  io.hass.description="Flash a self-boot firmware image to an ADAU145x SigmaDSP boot EEPROM" \
  io.hass.type="addon" \
  io.hass.version="0.1.0"
