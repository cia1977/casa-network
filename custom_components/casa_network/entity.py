from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from .const import DOMAIN


class SourceMixin:
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry, key, ids):
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": "Casa Network"}
        self.ids = tuple(dict.fromkeys(ids))

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if self.ids:
            self.async_on_remove(async_track_state_change_event(self.hass, self.ids, self._changed))

    @callback
    def _changed(self, event):
        self.async_write_ha_state()

    def status(self, entity_id):
        state = self.hass.states.get(entity_id)
        return state.state if state else None
