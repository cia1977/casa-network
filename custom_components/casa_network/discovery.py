"""Match SRM registry keys without reading client names or addresses."""
KEYS = {
    "wan_connected": "online", "behind_nat": "nat", "port_wp1_link": "wanport",
    **{f"port_lp{i}_link": f"lan{i}" for i in range(1, 5)},
    "cpu_load": "rcpu", "memory_usage": "rram", "download_rate": "rx",
    "upload_rate": "tx", "clients": "clients", "wifi_clients_2_4ghz": "wifi24",
    "wifi_clients_5ghz": "wifi5", "wired_clients": "wired",
}
BINARY = {"online", "nat", "wanport", "lan1", "lan2", "lan3", "lan4"}


def discover(entries, options):
    manual = dict(options)
    if not manual.pop("auto_srm", True):
        return manual
    groups = {}
    for item in entries:
        if item.platform != "synology_srm_router" or item.disabled_by or not item.device_id:
            continue
        key = item.translation_key
        if key == "port_link":
            key = next((k for k in KEYS if k.startswith("port_")
                        and item.unique_id.endswith("_" + k)), None)
        target = KEYS.get(key)
        if not target or item.domain != ("binary_sensor" if target in BINARY else "sensor"):
            continue
        groups.setdefault(item.device_id, {}).setdefault(target, []).append(item.entity_id)
    routers = [g for g in groups.values() if len(g.get("online", ())) == 1
               and manual.get("online", g["online"][0]) == g["online"][0]]
    if len(routers) != 1:
        return manual
    return {**{k: ids[0] for k, ids in routers[0].items() if len(ids) == 1}, **manual}
