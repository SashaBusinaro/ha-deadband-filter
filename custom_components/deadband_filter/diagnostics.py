"""Diagnostics support for Deadband Filter."""

from typing import TYPE_CHECKING, Any

from .const import CONF_SOURCE

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .sensor import DeadbandFilterSensor


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    sensor: DeadbandFilterSensor | None = getattr(entry, "runtime_data", None)
    source_id = entry.data.get(CONF_SOURCE)
    source_state = hass.states.get(source_id) if isinstance(source_id, str) else None

    return {
        "entry": {
            "title": entry.title,
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "source_state": (
            {
                "state": source_state.state,
                "attributes": dict(source_state.attributes),
                "last_updated": source_state.last_updated.isoformat(),
            }
            if source_state
            else None
        ),
        "sensor": sensor.get_diagnostics() if sensor is not None else None,
    }
