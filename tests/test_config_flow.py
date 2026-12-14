"""Unit tests for the DeadbandFilter config flow and options flow."""

from unittest.mock import MagicMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import ATTR_FRIENDLY_NAME, CONF_NAME
from homeassistant.core import State
from homeassistant.data_entry_flow import AbortFlow, FlowResultType

from custom_components.deadband_filter.config_flow import (
    DeadbandFilterConfigFlow,
    DeadbandFilterOptionsFlow,
    _validate_criteria,
)
from custom_components.deadband_filter.const import (
    CONF_DELTA,
    CONF_HEARTBEAT,
    CONF_MODE,
    CONF_PERCENTAGE,
    CONF_PRECISION,
    CONF_SOURCE,
    DEFAULT_MODE,
    MODE_ALL,
    MODE_ANY,
)


def test_validate_criteria_variants() -> None:
    """Test criteria validation edge cases including float precision coercion."""
    # Empty inputs -> error
    errors, _ = _validate_criteria({})
    assert errors == {"base": "no_filter_criteria"}

    # Invalid delta / percentage
    errors, _ = _validate_criteria({CONF_DELTA: -5})
    assert errors == {CONF_DELTA: "invalid_delta"}

    errors, _ = _validate_criteria({CONF_PERCENTAGE: 0})
    assert errors == {CONF_PERCENTAGE: "invalid_percentage"}

    # Invalid non-finite values
    errors, _ = _validate_criteria({CONF_DELTA: float("nan")})
    assert errors == {CONF_DELTA: "invalid_delta"}

    # Invalid precision (non-integer, out of range, bool)
    for bad_precision in (-1, 11, 1.5, True, float("inf")):
        errors, _ = _validate_criteria({CONF_DELTA: 10, CONF_PRECISION: bad_precision})
        assert errors == {CONF_PRECISION: "invalid_precision"}

    # Negative heartbeat dict -> error
    errors, _ = _validate_criteria({CONF_DELTA: 10, CONF_HEARTBEAT: {"seconds": -5}})
    assert errors == {CONF_HEARTBEAT: "invalid_heartbeat"}

    # Zero heartbeat dict -> treated as unset
    errors, options = _validate_criteria(
        {
            CONF_DELTA: 10.0,
            CONF_HEARTBEAT: {"hours": 0, "minutes": 0, "seconds": 0},
        }
    )
    assert not errors
    assert CONF_HEARTBEAT not in options

    # Float precision from UI NumberSelector is coerced to int
    errors, options = _validate_criteria(
        {
            CONF_DELTA: 10,
            CONF_PERCENTAGE: 5.0,
            CONF_PRECISION: 2.0,
        }
    )
    assert not errors
    assert options[CONF_DELTA] == 10.0
    assert options[CONF_PERCENTAGE] == 5.0
    assert options[CONF_MODE] == DEFAULT_MODE
    assert options[CONF_PRECISION] == 2
    assert isinstance(options[CONF_PRECISION], int)


@pytest.mark.asyncio
async def test_config_flow_user_step_success() -> None:
    """Test successful user step stores source in data and thresholds in options."""
    hass = MagicMock()
    source_state = State("sensor.power_raw", "100.0", {ATTR_FRIENDLY_NAME: "Raw Power"})
    hass.states.get.return_value = source_state

    flow = DeadbandFilterConfigFlow()
    flow.hass = hass

    with patch.object(flow, "async_set_unique_id", return_value=None) as mock_set_id:
        result = await flow.async_step_user(
            user_input={
                CONF_SOURCE: "sensor.power_raw",
                CONF_DELTA: 25.0,
                CONF_PERCENTAGE: 5.0,
                CONF_MODE: MODE_ALL,
                CONF_HEARTBEAT: {"minutes": 5},
                CONF_PRECISION: 1.0,  # NumberSelector yields float
            }
        )

    mock_set_id.assert_called_once_with("sensor.power_raw_deadband_filtered")
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Raw Power Filtered"
    assert result["data"] == {CONF_SOURCE: "sensor.power_raw"}
    assert result["options"][CONF_DELTA] == 25.0
    assert result["options"][CONF_PERCENTAGE] == 5.0
    assert result["options"][CONF_MODE] == MODE_ALL
    assert result["options"][CONF_PRECISION] == 1
    assert isinstance(result["options"][CONF_PRECISION], int)


@pytest.mark.asyncio
async def test_config_flow_custom_name_and_mode_default() -> None:
    """Test custom name trimming and default mode=all when omitted."""
    hass = MagicMock()
    hass.states.get.return_value = None

    flow = DeadbandFilterConfigFlow()
    flow.hass = hass

    with patch.object(flow, "async_set_unique_id", return_value=None):
        result = await flow.async_step_user(
            user_input={
                CONF_SOURCE: "sensor.power_raw",
                CONF_NAME: "  My Power  ",
                CONF_DELTA: 15.0,
            }
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "My Power"
    assert result["options"][CONF_MODE] == MODE_ALL


@pytest.mark.asyncio
async def test_config_flow_title_from_entity_registry() -> None:
    """Test config flow title resolution from entity registry when name is omitted."""
    hass = MagicMock()
    mock_entry = MagicMock()
    mock_entry.name = "Power Home Appliances"
    mock_entry.original_name = "Shelly Power"

    mock_ent_reg = MagicMock()
    mock_ent_reg.async_get.return_value = mock_entry
    hass.data = {"entity_registry": mock_ent_reg}
    hass.states.get.return_value = None

    flow = DeadbandFilterConfigFlow()
    flow.hass = hass

    with patch.object(flow, "async_set_unique_id", return_value=None):
        result = await flow.async_step_user(
            user_input={
                CONF_SOURCE: "sensor.shellyem_channel_1_power",
                CONF_DELTA: 15.0,
            }
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Power Home Appliances Filtered"


@pytest.mark.asyncio
async def test_config_flow_title_fallback_object_id() -> None:
    """Test config flow title fallback to object ID when registry and state missing."""
    hass = MagicMock()
    mock_ent_reg = MagicMock()
    mock_ent_reg.async_get.return_value = None
    hass.data = {"entity_registry": mock_ent_reg}
    hass.states.get.return_value = None

    flow = DeadbandFilterConfigFlow()
    flow.hass = hass

    with patch.object(flow, "async_set_unique_id", return_value=None):
        result = await flow.async_step_user(
            user_input={
                CONF_SOURCE: "sensor.shellyem_channel_1_power",
                CONF_DELTA: 15.0,
            }
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Shellyem Channel 1 Power Filtered"


@pytest.mark.asyncio
async def test_config_flow_user_step_no_criteria() -> None:
    """Test config flow validation error when no criteria provided."""
    hass = MagicMock()
    flow = DeadbandFilterConfigFlow()
    flow.hass = hass

    result = await flow.async_step_user(
        user_input={
            CONF_SOURCE: "sensor.power_raw",
        }
    )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "no_filter_criteria"


@pytest.mark.asyncio
async def test_config_flow_already_configured_aborts() -> None:
    """Test config flow aborts when source sensor is already configured."""
    hass = MagicMock()
    flow = DeadbandFilterConfigFlow()
    flow.hass = hass

    with (
        patch.object(flow, "async_set_unique_id", return_value=None),
        patch.object(
            flow,
            "_abort_if_unique_id_configured",
            side_effect=AbortFlow("already_configured"),
        ),
        pytest.raises(AbortFlow) as exc_info,
    ):
        await flow.async_step_user(
            user_input={
                CONF_SOURCE: "sensor.power_raw",
                CONF_DELTA: 15.0,
            }
        )

    assert exc_info.value.reason == "already_configured"


@pytest.mark.asyncio
async def test_options_flow_update_and_clear_fields() -> None:
    """Test options flow updates values and cleanly clears removed fields."""
    hass = MagicMock()
    mock_entry = MagicMock(spec=config_entries.ConfigEntry)
    mock_entry.entry_id = "test_entry_id"
    mock_entry.data = {CONF_SOURCE: "sensor.power_raw"}
    mock_entry.options = {
        CONF_DELTA: 20.0,
        CONF_PERCENTAGE: 10.0,
        CONF_MODE: MODE_ALL,
        CONF_HEARTBEAT: {"minutes": 5},
        CONF_PRECISION: 2,
    }
    hass.config_entries.async_get_known_entry.return_value = mock_entry

    options_flow = DeadbandFilterOptionsFlow()
    options_flow.hass = hass
    options_flow.handler = "test_entry_id"

    # Initial form renders without errors
    form_result = await options_flow.async_step_init()
    assert form_result["type"] == FlowResultType.FORM

    # Clear percentage, precision, and zero out heartbeat; switch mode to any
    result = await options_flow.async_step_init(
        user_input={
            CONF_DELTA: 30.0,
            CONF_MODE: MODE_ANY,
            CONF_HEARTBEAT: {"hours": 0, "minutes": 0, "seconds": 0},
        }
    )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_DELTA: 30.0,
        CONF_MODE: MODE_ANY,
    }
    assert CONF_PERCENTAGE not in result["data"]
    assert CONF_HEARTBEAT not in result["data"]
    assert CONF_PRECISION not in result["data"]
    assert CONF_SOURCE not in result["data"]
