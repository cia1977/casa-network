"""Local sources only. All bindings are optional and replaceable."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig
from .discovery import BINARY
from .const import DEFAULTS, DOMAIN, GROUPS


class CasaFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
        found = {k: v for k, v in DEFAULTS.items() if self.hass.states.get(v) is not None}
        return self.async_create_entry(title="Casa Network", data={}, options=found)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Sources()


class Sources(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=list(GROUPS))

    async def async_step_router(self, user_input=None):
        return self._edit("router", user_input)

    async def async_step_modem(self, user_input=None):
        return self._edit("modem", user_input)

    async def async_step_system(self, user_input=None):
        return self._edit("system", user_input)

    def _edit(self, group, user_input):
        current = dict(self.config_entry.options)
        if user_input is not None:
            for key in GROUPS[group]:
                current.pop(key, None)
                if key == "auto_srm" or user_input.get(key):
                    current[key] = user_input[key]
            return self.async_create_entry(title="", data=current)
        registry = er.async_get(self.hass)
        excluded = [e.entity_id for e in registry.entities.values() if e.platform == DOMAIN]
        fields = {}
        for key in GROUPS[group]:
            if key == "auto_srm":
                fields[vol.Required(key, default=current.get(key, True))] = bool
                continue
            domain = "binary_sensor" if key in BINARY else (
                ["binary_sensor", "sensor"] if key == "cable" else "sensor")
            fields[vol.Optional(key)] = EntitySelector(EntitySelectorConfig(domain=domain, exclude_entities=excluded))
        return self.async_show_form(
            step_id=group,
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), current),
        )
