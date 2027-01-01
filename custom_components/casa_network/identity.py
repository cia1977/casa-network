"""Read-only identification for the administrator's network views."""
from collections import defaultdict
import re


def identities(config, runtime, rows, lookup):
    rows = rows or []
    by_ip = defaultdict(set)
    addresses = set()
    for row in rows:
        mac = row.get("mac")
        if not mac:
            continue
        addresses.add(mac)
        if row.get("online", True) and row.get("ip"):
            by_ip[row["ip"]].add(mac)
    deco = runtime.get("deco")
    unit = deco.data if deco else {}
    if unit.get("mac") and not unit.get("error"):
        for mac, row in [(unit["mac"], unit), *unit.get("members", {}).items()]:
            addresses.add(mac)
            if row.get("ip"):
                by_ip[row["ip"]].add(mac)

    known = {}
    for mac in addresses:
        if not re.fullmatch(r"(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}", mac):
            continue
        device = lookup(mac.lower())
        if not device or device.disabled_by is not None:
            continue
        name = device.name_by_user or device.name or device.model
        if name:
            known[mac] = dict(name=str(name)[:100], model=str(device.model or "")[:90],
                              source="Home Assistant · MAC", manual=bool(device.name_by_user),
                              manufacturer=str(getattr(device,"manufacturer",None) or "")[:64],
                              device_id=str(getattr(device,"id",""))[:48])

    extra = {}
    candidates = defaultdict(list)

    def add(ip, name, model, source, icon, live):
        if ip:
            candidates[ip].append(dict(ip=ip, name=name, model=model, source=source,
                                       icon=icon, live=live))

    switch = runtime.get("tplink")
    if switch and switch.snapshot.get("ports") and not switch.snapshot.get("error"):
        add(config["tplink"]["host"], "TP-Link TL-SG1024DE", "24 port", "TP-Link",
            "switch", True)
    recorder = runtime.get("nvr")
    if recorder:
        data = recorder.data
        if data.get("model") and not data.get("error"):
            add(recorder.cfg["host"], "Hikvision NVR", data["model"], "ISAPI", "cctv", True)
        for i, ip in enumerate(recorder.cfg.get("doors", []), 1):
            add(ip, f"Kaputelefon {i}", "", "Beállított cím", "doorbell-video", False)

    def identify(mac, item):
        previous = known.get(mac, {})
        if previous.get("manual"):
            item = dict(item, name=previous["name"], model=item["name"]+" · "+item["model"])
        known[mac] = {**previous,**item}

    for ip, options in candidates.items():
        if len(options) != 1 or len(by_ip[ip]) > 1:
            continue
        item = options[0]
        if by_ip[ip]:
            identify(next(iter(by_ip[ip])), item)
        elif item["live"]:
            extra[ip] = item

    if unit.get("mac") and not unit.get("error"):
        model = unit.get("model") or ""
        name = model if model.lower().startswith("deco") else "Deco "+model
        identify(unit["mac"], dict(name=name, model="", source="TP-Link Deco",
                                   icon="access-point"))
    return {"known": known, "extra": extra}


def inventory_names(hass, entry, rows):
    from homeassistant.helpers import device_registry as dr
    registry = dr.async_get(hass)
    index = {}
    for device in registry.devices.values():
        if device.disabled_by is not None:
            continue
        for kind, address in device.connections:
            if kind == dr.CONNECTION_NETWORK_MAC:
                key = address.lower()
                index[key] = None if key in index else device
    return identities(entry.data, entry.runtime_data, rows, index.get)
