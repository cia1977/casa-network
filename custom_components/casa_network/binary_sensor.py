from .native import MODEM, BOOL, LABELS, UNITS, Direct
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from .entity import SourceMixin
from .metrics import connectivity


async def async_setup_entry(hass, entry, async_add_entities):
    if "modem_model" in entry.data:
        from .gateway.binary_sensor import async_setup_entry as setup_gateway
        return await setup_gateway(hass, entry, async_add_entities)
    if entry.runtime_data["modem"]:
        async_add_entities([Reading(entry, k) for k in MODEM if k == "cable"])
    if entry.runtime_data["poller"]:
        async_add_entities([Reading(entry, k) for k in LABELS if k in BOOL])
    if source := entry.runtime_data["sources"].get("online"):
        async_add_entities([Wan(entry, "wan", [source])])


class Wan(SourceMixin, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self):
        return connectivity(self.status(self.ids[0]))

class Reading(Direct, BinarySensorEntity):
    @property
    def is_on(self):
        return (self.coordinator.data or {}).get(self.key)
