import json

from mqtt_bridge import AVAIL_TOPIC, STATE_TOPIC, discovery_configs, state_payload
from presence import AVAILABILITIES, Presence


def test_state_payload():
    data = json.loads(state_payload(Presence("In a meeting", "Busy", True)))
    assert data == {"status": "In a meeting", "availability": "Busy", "signed_in": "ON", "in_call": "ON",
                    "out_of_office": False}
    data = json.loads(state_payload(Presence("Signed out", "Unknown", False)))
    assert data["signed_in"] == "OFF" and data["in_call"] == "OFF"


def test_discovery():
    configs = discovery_configs()
    assert len(configs) == 4
    ids = set()
    for topic, cfg in configs.items():
        assert topic.startswith("homeassistant/") and topic.endswith("/config")
        assert cfg["state_topic"] == STATE_TOPIC
        assert cfg["availability_topic"] == AVAIL_TOPIC
        ids.add(cfg["unique_id"])
        json.dumps(cfg)
    assert len(ids) == 4
    enum = next(c for c in configs.values() if c.get("device_class") == "enum")
    # Every availability the parser can produce must be a valid enum option.
    assert enum["options"] == AVAILABILITIES
