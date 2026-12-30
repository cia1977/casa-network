from homeassistant.components.sensor import SensorEntity
from .entity import SourceMixin
from .metrics import missing


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Missing(entry, "missing", entry.runtime_data.values())])


class Missing(SourceMixin, SensorEntity):
    _attr_icon = "mdi:lan-disconnect"

    @property
    def native_value(self):
        return missing(self.status(eid) for eid in self.ids) if self.ids else None
