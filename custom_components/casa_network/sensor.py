from .native import MODEM, BOOL, LABELS, UNITS, Direct
from homeassistant.components.sensor import SensorEntity
from .entity import SourceMixin
from .metrics import missing


async def async_setup_entry(hass, entry, async_add_entities):
    if "modem_model" in entry.data:
        from .gateway.sensor import async_setup_entry as setup_gateway
        return await setup_gateway(hass, entry, async_add_entities)
    if entry.runtime_data["modem"]:
        async_add_entities([Reading(entry, k) for k in MODEM if k != "cable"])
    if entry.runtime_data["poller"]:
        async_add_entities([Reading(entry, k) for k in LABELS if k not in BOOL])
    async_add_entities([Missing(entry, "missing", [v for k, v in entry.runtime_data["sources"].items() if not k.endswith("_speed")])])


class Missing(SourceMixin, SensorEntity):
    _attr_icon = "mdi:lan-disconnect"

    @property
    def native_value(self):
        return missing(self.status(eid) for eid in self.ids) if self.ids else None

class Reading(Direct, SensorEntity):
    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self.key)

    @property
    def native_unit_of_measurement(self):
        return UNITS.get(self.key)
