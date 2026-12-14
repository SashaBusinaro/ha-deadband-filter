"""Helper utilities for deadband_filter."""

import math
from typing import Any

from homeassistant.core import HomeAssistant, split_entity_id
from homeassistant.helpers import entity_registry as er

from .const import DEFAULT_NAME_SUFFIX


def resolve_default_name(hass: HomeAssistant, source_entity_id: str) -> str:
    """Resolve default filtered sensor name from registry, state, or entity ID."""
    try:
        ent_reg = er.async_get(hass)
        source_entry = ent_reg.async_get(source_entity_id)
    except KeyError, AttributeError:
        source_entry = None

    source_state = hass.states.get(source_entity_id)

    if source_entry and (
        (isinstance(source_entry.name, str) and source_entry.name)
        or (isinstance(source_entry.original_name, str) and source_entry.original_name)
    ):
        base_name = source_entry.name or source_entry.original_name
    elif source_state and isinstance(source_state.name, str) and source_state.name:
        base_name = source_state.name
    else:
        base_name = split_entity_id(source_entity_id)[1].replace("_", " ").title()

    return f"{base_name} {DEFAULT_NAME_SUFFIX}"


def parse_finite_float(raw: Any) -> float | None:
    """Parse a value as a finite float, returning None if invalid."""
    if isinstance(raw, bool):
        return None
    try:
        val = float(raw)
    except ValueError, TypeError:
        return None
    return val if math.isfinite(val) else None
