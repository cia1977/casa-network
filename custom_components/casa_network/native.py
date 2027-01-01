"""Home Assistant bridge for the optional direct SRM connection."""
from datetime import timedelta
import logging

from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator
from .cg3006 import Modem
from .const import DOMAIN
from .discovery import BINARY
from .srm import Failure, Router, PORTS

LABELS = {
    "online": "WAN IPv4", "nat": "NAT mögött", "external": "Külső SRM-hozzáférés",
    "rcpu": "Router CPU", "rram": "Router RAM", "rx": "Router letöltés", "tx": "Router feltöltés",
    "clients": "Kliensek", "wired": "Vezetékes kliensek", "wifi24": "2,4 GHz-es kliensek",
    "wifi5": "5 GHz-es kliensek", "wanport": "WAN port",
    **{f"lan{i}": f"LAN {i}" for i in range(1, 5)},
}
UNITS = {"rcpu": "%", "rram": "%", "rx": "Mbit/s", "tx": "Mbit/s"}
for key in PORTS.values():
    LABELS[key+"_speed"] = LABELS[key]+" sebesség"
    UNITS[key+"_speed"] = "Mbit/s"
BOOL = BINARY | {"external"}


class Poller(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        self.router = Router(entry.data["srm"])
        self.failure = None
        super().__init__(hass, logging.getLogger(__name__), name="Casa Network SRM",
                         config_entry=entry,
                         update_interval=timedelta(seconds=entry.data["srm"]["interval"]))

    async def _async_update_data(self):
        try:
            values = await self.router.sample()
        except Failure as err:
            self.failure = str(err)
            return {}
        self.failure = None
        return values


def uid(entry, key):
    return f"{entry.entry_id}_direct_{key}"


class Direct(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry, key):
        super().__init__(entry.runtime_data["modem" if key in MODEM else "poller"])
        self.key = key
        self._attr_unique_id = uid(entry, key)
        self._attr_name = "CG3006 " + MODEM[key] if key in MODEM else "SRM " + LABELS[key]
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": "Casa Network"}

    @property
    def available(self):
        return super().available and self.key in (self.coordinator.data or {})

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data or {}
        if self.key=="modem_temp":
            return {"temp_source":data.get("temp_source"),"temp_mode":data.get("temp_mode","auto")}
        if self.key in ("ds_count", "us_count"):
            return {"channels": data.get("down_rows" if self.key == "ds_count" else "up_rows", [])}
        if self.key == "errors":
            return {"measured_channels": data.get("error_channels")}
        if self.key + "_speed" in data:
            return {"link_speed_mbps": data[self.key + "_speed"]}
        return {}


MODEM = {
    "cable":"Kétirányú csatornazár", "ds":"Minimum DS", "ds_max":"Maximum DS",
    "us":"Maximum US", "us_min":"Minimum US", "snr":"Minimum SNR",
    "ds_count":"Vételi csatornák", "us_count":"Adási csatornák",
    "errors":"Javíthatatlan hibák", "modem_uptime":"Üzemidő",
    "modem_temp":"Hőmérséklet", "cm_status":"Lekérdezés",
}
UNITS.update(ds="dBmV",ds_max="dBmV",us="dBmV",us_min="dBmV",snr="dB",modem_temp="°C",modem_uptime="s")


class ModemPoller(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        self.unit_mode=entry.data.get("insights",{}).get("modem_unit","auto")
        self.client = Modem(entry.data["cg3006"])
        super().__init__(hass, logging.getLogger(__name__), name="Casa Network CG3006",
                         config_entry=entry, update_interval=timedelta(seconds=entry.data["cg3006"]["interval"]))

    async def _async_update_data(self):
        try:
            from .modem_units import normalize
            data=normalize(await self.client.sample(),self.unit_mode,"modem_temp")
            return {**data, "cm_status":"ok"}
        except Failure as err:
            return {"cm_status":str(err)}
