"""Only expose the modem report with the upstream allowlist."""
from .gateway.diagnostics import build_diagnostics


async def async_get_config_entry_diagnostics(hass, entry):
    if "modem_model" in entry.data:
        return build_diagnostics(hass, entry)
    return {"overview": True}
