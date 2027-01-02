"""Read-only local observation. Never record MQTT payloads or camera images."""
from datetime import datetime
from time import time

WATCH = {
    "event.kaputelefon_ring": "ring",
    "sensor.kaputelefon_call_state": "call",
    "event.kaputelefon_motion_detection": "motion",
    "binary_sensor.kaputelefon_motion": "binary",
}
CAMS = ("camera.ds_kv8113_wme1_b_mainstream",)
MISSING = {"unavailable", "unknown", None}


class Intercom:
    def __init__(self, state, cameras):
        self.data = state.setdefault("intercom", {"calls": [], "log": []})
        self.cameras = tuple(dict.fromkeys([*cameras, *CAMS]))
        self.prune(time())

    def prune(self, now):
        for key in ("calls", "log"):
            self.data[key] = [v for v in self.data[key] if 0 <= now-v["at"] < 86400][-40:]

    def observe(self, entity, before, after, now):
        if before == after or after in MISSING:
            return False
        key = WATCH[entity]
        if key in ("ring", "motion"):
            try:
                stamp = datetime.fromisoformat(after)
                if stamp.tzinfo is None or not -5 <= now-stamp.timestamp() <= 30:
                    return False
            except (ValueError, OverflowError):
                return False
        elif before in MISSING:
            return False
        elif key == "binary" and after != "on":
            return False
        elif key == "call" and after != "ringing":
            key = after if after in ("idle", "talking", "answered", "hangup") else "change"
        self.prune(now)
        if key in ("ring", "call"):
            calls = self.data["calls"]
            if not calls or now-calls[-1]["at"] > 8:
                calls.append({"at": now, "ring": 0, "call": 0})
            calls[-1][key] += 1
        self.data["log"].append({"at": now, "kind": key})
        self.prune(now)
        return True

    def view(self, get, now):
        self.prune(now)
        def status(entity):
            obj = get(entity)
            return obj.state if obj else "missing"
        cameras = {e: status(e) for e in self.cameras if get(e)}
        if not cameras and not self.data["log"] and not any(get(e) for e in WATCH):
            return None
        return {**self.data, "cameras": cameras, "states": {v: status(k) for k,v in WATCH.items()}}


def attach(hass, entry, health):
    from homeassistant.core import callback
    from homeassistant.helpers.event import async_track_state_change_event
    cfg = entry.data.get("nvr") or {}
    cameras = list(cfg.get("door_cameras", {}).values())
    for ip in cfg.get("doors", []):
        cameras.append("camera." + ip.replace(".", "_"))
    # Generic camera entities may use an IP-derived name even without an NVR mapping.
    for label, (ip, _) in health.targets.items():
        if label.startswith("Kaputelefon ") and ip:
            cameras.append("camera." + ip.replace(".", "_"))
    monitor = Intercom(health.state, cameras)

    @callback
    def changed(event):
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if new and not health.stopped and monitor.observe(
                event.data["entity_id"], old.state if old else None, new.state, time()):
            health.store.async_delay_save(lambda: health.state, 10)

    entry.async_on_unload(async_track_state_change_event(hass, list(WATCH), changed))
    return monitor
