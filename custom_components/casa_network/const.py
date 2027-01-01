DOMAIN = "casa_network"
PATH = "casa-network"
VERSION = "0.11.0"
# Ordered lists specify the editable bindings, not router credentials.
GROUPS = {
    "router": ("online", "latency", "rx", "tx", "clients", "wifi24", "wifi5", "wired", "rcpu", "rram", "nat", "wanport", "lan1", "lan2", "lan3", "lan4", "auto_srm"),
    "modem": ("cable", "ds", "us", "snr", "errors", "modem_temp", "modem_uptime"),
    "system": ("cpu", "ram", "temp", "volume", "space", "used", "nasrx", "nastx",
               "hacpu", "hatemp", "disk", "backup", "drive1", "drive2", "drive3", "drive4",
               "temp1", "temp2", "temp3", "temp4"),
}
DEFAULTS = {
    "cpu": "sensor.server_cpu_kihasznaltsag_osszesen",
    "ram": "sensor.server_memoriahasznalat_valos",
    "temp": "sensor.server_homerseklet",
    "volume": "sensor.server_volume_1_allapot",
    "space": "sensor.server_volume_1_kotet_hasznaltsag",
    "used": "sensor.server_volume_1_felhasznalt_terulet",
    "nasrx": "sensor.server_letoltesi_sebesseg",
    "nastx": "sensor.server_feltoltesi_sebesseg",
    "hacpu": "sensor.system_monitor_processzor_hasznalat",
    "hatemp": "sensor.system_monitor_processzor_homerseklet",
    "disk": "sensor.system_monitor_szabad_lemezterulet",
    "backup": "sensor.backup_last_successful_automatic_backup",
    **{f"drive{i}": f"sensor.server_meghajto_{i}_allapot" for i in range(1,5)},
    **{f"temp{i}": f"sensor.server_meghajto_{i}_homerseklet" for i in range(1,5)},
}
