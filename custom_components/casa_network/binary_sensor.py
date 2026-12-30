from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from .entity import SourceMixin
from .metrics import connectivity


async def async_setup_entry(hass, entry, async_add_entities):
    if source := entry.runtime_data.get("online"):
        async_add_entities([Wan(entry, "wan", [source])])


class Wan(SourceMixin, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self):
        return connectivity(self.status(self.ids[0]))
