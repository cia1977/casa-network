"""Casa Network local, read-only overview."""
from pathlib import Path
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.helpers import entity_registry as er
from .discovery import discover
from .const import DOMAIN, PATH, VERSION

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
URL = "/casa-network-assets/panel.js"


async def async_setup_entry(hass, entry):
    entry.runtime_data = discover(er.async_get(hass).entities.values(), entry.options)
    if DOMAIN not in hass.data:
        await hass.http.async_register_static_paths([
            StaticPathConfig(URL, str(Path(__file__).with_name("panel.js")), False)
        ])
        hass.data[DOMAIN] = True
    await panel_custom.async_register_panel(
        hass, frontend_url_path=PATH, webcomponent_name="casa-network-panel",
        sidebar_title="Casa Network", sidebar_icon="mdi:lan",
        module_url=f"{URL}?v={VERSION}", require_admin=True,
        config={"sources": entry.runtime_data, "version": VERSION},
    )
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        frontend.async_remove_panel(hass, PATH)
        raise
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    frontend.async_remove_panel(hass, PATH)
    return True
