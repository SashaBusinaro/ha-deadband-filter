"""Unit tests for integration lifecycle (__init__.py) and diagnostics."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.const import Platform
from homeassistant.core import State

from custom_components.deadband_filter import (
    PLATFORMS,
    async_reload_entry,
    async_setup,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.deadband_filter.const import (
    CONF_DELTA,
    CONF_MODE,
    CONF_SOURCE,
    MODE_ALL,
)
from custom_components.deadband_filter.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.deadband_filter.sensor import (
    DeadbandFilterOptions,
    DeadbandFilterSensor,
)


@pytest.mark.asyncio
async def test_integration_lifecycle() -> None:
    """Test async_setup, async_setup_entry, async_unload_entry, and reload."""
    hass = MagicMock()
    hass.config_entries.async_forward_entry_setups = AsyncMock()
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    hass.config_entries.async_reload = AsyncMock()

    entry = MagicMock()
    entry.entry_id = "entry_123"
    entry.add_update_listener = MagicMock(return_value=MagicMock())

    assert await async_setup(hass, {}) is True
    assert await async_setup_entry(hass, entry) is True
    hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
        entry, PLATFORMS
    )
    assert PLATFORMS == [Platform.SENSOR]
    entry.async_on_unload.assert_called_once()

    await async_reload_entry(hass, entry)
    hass.config_entries.async_reload.assert_awaited_once_with("entry_123")

    assert await async_unload_entry(hass, entry) is True
    hass.config_entries.async_unload_platforms.assert_awaited_once_with(
        entry, PLATFORMS
    )


@pytest.mark.asyncio
async def test_diagnostics() -> None:
    """Test config entry diagnostics output."""
    hass = MagicMock()
    hass.states.get.return_value = State(
        "sensor.power_raw", "250.0", {"unit_of_measurement": "W"}
    )

    sensor = DeadbandFilterSensor(
        hass=hass,
        source_entity_id="sensor.power_raw",
        custom_name="Power Filtered",
        unique_id="entry_123",
        options=DeadbandFilterOptions(delta=15.0, mode=MODE_ALL),
    )

    entry = MagicMock()
    entry.title = "Power Filtered"
    entry.data = {CONF_SOURCE: "sensor.power_raw"}
    entry.options = {CONF_DELTA: 15.0, CONF_MODE: MODE_ALL}
    entry.runtime_data = sensor

    diag = await async_get_config_entry_diagnostics(hass, entry)

    assert diag["entry"]["title"] == "Power Filtered"
    assert diag["entry"]["data"] == {CONF_SOURCE: "sensor.power_raw"}
    assert diag["entry"]["options"] == {CONF_DELTA: 15.0, CONF_MODE: MODE_ALL}
    assert diag["source_state"]["state"] == "250.0"
    assert diag["sensor"]["source"] == "sensor.power_raw"
    assert diag["sensor"]["options"][CONF_MODE] == MODE_ALL
    assert diag["sensor"]["total_published_updates"] == 0
