"""Publish the status to Home Assistant through MQTT discovery."""

from __future__ import annotations

import json
import logging

import paho.mqtt.client as mqtt

from presence import AVAILABILITIES, Presence

log = logging.getLogger(__name__)

BASE = "teams_presence"
AVAIL_TOPIC = f"{BASE}/availability"
STATE_TOPIC = f"{BASE}/state"
DISCOVERY_PREFIX = "homeassistant"

DEVICE = {
    "identifiers": ["teams_presence_app"],
    "name": "Microsoft Teams",
    "manufacturer": "nict41",
    "model": "Teams Presence app",
}


def state_payload(p: Presence) -> str:
    return json.dumps(
        {
            "status": p.status,
            "availability": p.availability,
            "signed_in": "ON" if p.signed_in else "OFF",
            "in_call": "ON" if p.in_call else "OFF",
            "out_of_office": p.out_of_office,
            "ringing": "ON" if p.ringing else "OFF",
            "caller": p.caller,
        }
    )


def discovery_configs() -> dict[str, dict]:
    """Discovery topic -> config for every entity."""
    common = {
        "state_topic": STATE_TOPIC,
        "availability_topic": AVAIL_TOPIC,
        "device": DEVICE,
    }
    return {
        f"{DISCOVERY_PREFIX}/sensor/{BASE}/status/config": {
            **common,
            "name": "Status",
            "unique_id": "teams_presence_status",
            "default_entity_id": "sensor.teams_presence",
            "value_template": "{{ value_json.status }}",
            "json_attributes_topic": STATE_TOPIC,
            "json_attributes_template": "{{ {'availability': value_json.availability, "
            "'out_of_office': value_json.out_of_office} | tojson }}",
            "icon": "mdi:microsoft-teams",
        },
        f"{DISCOVERY_PREFIX}/sensor/{BASE}/availability/config": {
            **common,
            "name": "Availability",
            "unique_id": "teams_presence_availability",
            "default_entity_id": "sensor.teams_availability",
            "value_template": "{{ value_json.availability }}",
            "device_class": "enum",
            "options": AVAILABILITIES,
            "icon": "mdi:account-badge",
        },
        f"{DISCOVERY_PREFIX}/binary_sensor/{BASE}/in_call/config": {
            **common,
            "name": "In a call",
            "unique_id": "teams_presence_in_call",
            "default_entity_id": "binary_sensor.teams_in_call",
            "value_template": "{{ value_json.in_call }}",
            "icon": "mdi:phone-in-talk",
        },
        f"{DISCOVERY_PREFIX}/binary_sensor/{BASE}/ringing/config": {
            **common,
            "name": "Ringing",
            "unique_id": "teams_presence_ringing",
            "default_entity_id": "binary_sensor.teams_ringing",
            "value_template": "{{ value_json.ringing }}",
            "json_attributes_topic": STATE_TOPIC,
            "json_attributes_template": "{{ {'caller': value_json.caller} | tojson }}",
            "icon": "mdi:phone-ring",
        },
        f"{DISCOVERY_PREFIX}/binary_sensor/{BASE}/signed_in/config": {
            **common,
            "name": "Signed in",
            "unique_id": "teams_presence_signed_in",
            "default_entity_id": "binary_sensor.teams_signed_in",
            "value_template": "{{ value_json.signed_in }}",
            "device_class": "connectivity",
            "entity_category": "diagnostic",
        },
    }


class MqttBridge:
    def __init__(self, host: str, port: int, user: str = "", password: str = "") -> None:
        self._last: str | None = None
        try:  # paho-mqtt 2.x needs the callback version named; 1.x has no such argument
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id="teams_presence")
        except AttributeError:
            self.client = mqtt.Client(client_id="teams_presence")
        if user:
            self.client.username_pw_set(user, password or None)
        self.client.will_set(AVAIL_TOPIC, "offline", retain=True)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(1, 60)
        self.client.connect_async(host, port, keepalive=60)
        self.client.loop_start()

    def _announce(self) -> None:
        for topic, config in discovery_configs().items():
            self.client.publish(topic, json.dumps(config), retain=True)
        self.client.publish(AVAIL_TOPIC, "online", retain=True)
        if self._last is not None:
            self.client.publish(STATE_TOPIC, self._last, retain=True)

    def _on_connect(self, client, userdata, flags, rc) -> None:
        if rc != 0:
            log.error("MQTT connection refused (code %s)", rc)
            return
        log.info("Connected to MQTT")
        client.subscribe(f"{DISCOVERY_PREFIX}/status")
        self._announce()

    def _on_message(self, client, userdata, msg) -> None:
        # Home Assistant restarted: send discovery again.
        if msg.payload == b"online":
            self._announce()

    def publish(self, p: Presence) -> None:
        payload = state_payload(p)
        if payload == self._last:
            return
        self._last = payload
        self.client.publish(STATE_TOPIC, payload, retain=True)

    def stop(self) -> None:
        self.client.publish(AVAIL_TOPIC, "offline", retain=True).wait_for_publish(2)
        self.client.loop_stop()
        self.client.disconnect()
