from .native import MODEM, BOOL, LABELS, UNITS, Direct
from homeassistant.components.sensor import SensorEntity
from .entity import SourceMixin
from .metrics import missing


async def async_setup_entry(hass, entry, async_add_entities):
    if "modem_model" in entry.data:
        from .gateway.sensor import async_setup_entry as setup_gateway
        return await setup_gateway(hass, entry, async_add_entities)
    if entry.runtime_data.get("tplink"):
        async_add_entities([SwitchRate(entry,n,d) for n in range(1,25) for d in ("rx","tx")])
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


class SwitchRate(SensorEntity):
    """Optional individual packet rate entities, backed by the common poll."""
    _attr_should_poll = False
    _attr_entity_registry_enabled_default = False
    _attr_native_unit_of_measurement = "packets/s"
    _attr_state_class = "measurement"
    _attr_suggested_display_precision = 2

    def __init__(self, entry, number, direction):
        self.ports = entry.runtime_data["tplink"]
        self.index = number-1
        self.key = direction+"_pps"
        self._attr_unique_id = f"{entry.entry_id}_switch_{number}_{direction}"
        self._attr_name = f"Casa Network TP-Link {number:02} {direction.upper()}"
        self._attr_icon = "mdi:arrow-down" if direction == "rx" else "mdi:arrow-up"

    @property
    def native_value(self):
        snap = self.ports.snapshot
        if not snap.get("error") and len(snap["ports"]) > self.index:
            return snap["ports"][self.index].get(self.key)
        return None

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.ports.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda: self.ports.listeners.discard(self.async_write_ha_state))
