"""Unit tests for the DeadbandFilterSensor platform and deadband logic."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.components.sensor import (
    ATTR_STATE_CLASS,
    SensorExtraStoredData,
)
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_ICON,
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_PLATFORM,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import Event, EventStateChangedData, State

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
from custom_components.deadband_filter.sensor import (
    PLATFORM_SCHEMA,
    DeadbandFilterOptions,
    DeadbandFilterSensor,
    _parse_heartbeat,
    async_setup_entry,
    async_setup_platform,
)


def _create_test_sensor(
    options: DeadbandFilterOptions,
    source_id: str = "sensor.test",
    unique_id: str | None = None,
) -> DeadbandFilterSensor:
    """Create a configured test sensor with mocked async_write_ha_state."""
    hass = MagicMock()
    hass.states.get.return_value = None
    hass.is_running = True

    sensor = DeadbandFilterSensor(
        hass=hass,
        source_entity_id=source_id,
        custom_name=None,
        unique_id=unique_id,
        options=options,
    )
    sensor.entity_id = f"{source_id}_filtered"
    sensor.async_write_ha_state = MagicMock()  # type: ignore[method-assign]
    return sensor


def _state_event(entity_id: str, value: str, attrs: dict | None = None) -> Event:
    """Build a Home Assistant state_changed event for testing."""
    return Event(
        "state_changed",
        EventStateChangedData(
            entity_id=entity_id,
            old_state=None,
            new_state=State(entity_id, value, attributes=attrs or {}),
        ),
    )


def test_parse_heartbeat() -> None:
    """Test parsing various heartbeat representation formats."""
    assert _parse_heartbeat(None) is None
    assert _parse_heartbeat(timedelta(seconds=60)) == timedelta(seconds=60)
    assert _parse_heartbeat(300) == timedelta(seconds=300)
    assert _parse_heartbeat(45.5) == timedelta(seconds=45.5)
    assert _parse_heartbeat({"minutes": 5}) == timedelta(minutes=5)
    assert _parse_heartbeat("00:05:00") == timedelta(minutes=5)


def test_options_float_precision_coerced_to_int() -> None:
    """Test DeadbandFilterOptions coerces float precision to int."""
    opts = DeadbandFilterOptions(delta=10.0, precision=2.0)  # type: ignore[arg-type]
    assert opts.precision == 2
    assert isinstance(opts.precision, int)


def test_yaml_platform_schema_validation() -> None:
    """Test YAML PLATFORM_SCHEMA enforces bounds and required criteria."""
    # Valid config defaults mode to "all"
    valid = PLATFORM_SCHEMA(
        {
            CONF_PLATFORM: "deadband_filter",
            CONF_SOURCE: "sensor.power_raw",
            CONF_DELTA: 15,
            CONF_PERCENTAGE: 5,
            CONF_HEARTBEAT: "00:05:00",
            CONF_PRECISION: 1,
        }
    )
    assert valid[CONF_MODE] == MODE_ALL
    assert valid[CONF_DELTA] == 15.0
    assert valid[CONF_PERCENTAGE] == 5.0
    assert valid[CONF_HEARTBEAT] == timedelta(minutes=5)
    assert valid[CONF_PRECISION] == 1

    # Missing all criteria -> rejected
    with pytest.raises(vol.Invalid):
        PLATFORM_SCHEMA(
            {
                CONF_PLATFORM: "deadband_filter",
                CONF_SOURCE: "sensor.power_raw",
            }
        )

    # Zero heartbeat -> rejected (prevents 10 Hz loop)
    with pytest.raises(vol.Invalid):
        PLATFORM_SCHEMA(
            {
                CONF_PLATFORM: "deadband_filter",
                CONF_SOURCE: "sensor.power_raw",
                CONF_HEARTBEAT: 0,
            }
        )

    # Negative / zero delta -> rejected
    with pytest.raises(vol.Invalid):
        PLATFORM_SCHEMA(
            {
                CONF_PLATFORM: "deadband_filter",
                CONF_SOURCE: "sensor.power_raw",
                CONF_DELTA: 0,
            }
        )

    # Invalid precision -> rejected
    with pytest.raises(vol.Invalid):
        PLATFORM_SCHEMA(
            {
                CONF_PLATFORM: "deadband_filter",
                CONF_SOURCE: "sensor.power_raw",
                CONF_DELTA: 10,
                CONF_PRECISION: -1,
            }
        )


def test_sensor_init_and_static_attributes() -> None:
    """Test sensor initialization, default naming, and minimal static attributes."""
    options = DeadbandFilterOptions(delta=10.0)
    sensor = _create_test_sensor(options, source_id="sensor.power_raw")

    assert sensor.name == "Power Raw Filtered"
    assert sensor.unique_id is None
    assert sensor.available is True
    assert sensor.extra_state_attributes == {CONF_SOURCE: "sensor.power_raw"}


def test_sensor_init_from_entity_registry_name() -> None:
    """Test sensor initialization using entity registry configured name."""
    hass = MagicMock()
    mock_entry = MagicMock()
    mock_entry.name = "Power Home Appliances"
    mock_entry.original_name = "Shelly Power"

    mock_ent_reg = MagicMock()
    mock_ent_reg.async_get.return_value = mock_entry
    hass.data = {"entity_registry": mock_ent_reg}
    hass.states.get.return_value = None

    sensor = DeadbandFilterSensor(
        hass=hass,
        source_entity_id="sensor.shellyem_channel_1_power",
        custom_name=None,
        unique_id="custom_uid",
        options=DeadbandFilterOptions(delta=15.0),
    )

    assert sensor.name == "Power Home Appliances Filtered"
    assert sensor.unique_id == "custom_uid"


def test_sensor_init_does_not_attach_device_without_config_entry() -> None:
    """Test standalone/YAML sensor init does not attach device_entry."""
    hass = MagicMock()
    hass.states.get.return_value = None

    sensor = DeadbandFilterSensor(
        hass=hass,
        source_entity_id="sensor.shelly_power",
        custom_name=None,
        unique_id=None,
        options=DeadbandFilterOptions(delta=10.0),
    )

    assert sensor.device_entry is None


def test_sensor_init_from_entity_registry_original_name() -> None:
    """Test sensor initialization using original_name when name is unset."""
    hass = MagicMock()
    mock_entry = MagicMock()
    mock_entry.name = None
    mock_entry.original_name = "Power Home Appliances"

    mock_ent_reg = MagicMock()
    mock_ent_reg.async_get.return_value = mock_entry
    hass.data = {"entity_registry": mock_ent_reg}
    hass.states.get.return_value = None

    sensor = DeadbandFilterSensor(
        hass=hass,
        source_entity_id="sensor.shellyem_channel_1_power",
        custom_name=None,
        unique_id=None,
        options=DeadbandFilterOptions(delta=15.0),
    )

    assert sensor.name == "Power Home Appliances Filtered"


def test_sensor_init_from_source_state_when_registry_empty() -> None:
    """Test sensor initialization using source state name when registry empty."""
    hass = MagicMock()
    mock_ent_reg = MagicMock()
    mock_ent_reg.async_get.return_value = None
    hass.data = {"entity_registry": mock_ent_reg}
    hass.states.get.return_value = State(
        "sensor.power_raw", "100", {"friendly_name": "Living Room Power"}
    )

    sensor = DeadbandFilterSensor(
        hass=hass,
        source_entity_id="sensor.power_raw",
        custom_name=None,
        unique_id=None,
        options=DeadbandFilterOptions(delta=15.0),
    )

    assert sensor.name == "Living Room Power Filtered"


def test_sensor_init_custom_name_override() -> None:
    """Test custom name overrides registry and state."""
    hass = MagicMock()
    sensor = DeadbandFilterSensor(
        hass=hass,
        source_entity_id="sensor.shellyem_channel_1_power",
        custom_name="Custom Filtered Name",
        unique_id=None,
        options=DeadbandFilterOptions(delta=15.0),
    )

    assert sensor.name == "Custom Filtered Name"


def test_delta_filtering() -> None:
    """Test absolute delta threshold filtering."""
    sensor = _create_test_sensor(
        DeadbandFilterOptions(delta=40.0), source_id="sensor.power_raw"
    )
    now = datetime(2026, 9, 3, 12, 0, 0, tzinfo=UTC)

    with patch(
        "custom_components.deadband_filter.sensor.dt_util.utcnow", return_value=now
    ):
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "100.0"))
        assert sensor.native_value == 100.0
        assert sensor.async_write_ha_state.call_count == 1

        sensor._async_source_state_changed(_state_event("sensor.power_raw", "120.0"))
        assert sensor.native_value == 100.0
        assert sensor.get_diagnostics()["suppressed_since_last_publish"] == 1
        assert sensor.async_write_ha_state.call_count == 1

        sensor._async_source_state_changed(_state_event("sensor.power_raw", "135.0"))
        assert sensor.native_value == 100.0
        assert sensor.get_diagnostics()["suppressed_since_last_publish"] == 2
        assert sensor.async_write_ha_state.call_count == 1

        sensor._async_source_state_changed(_state_event("sensor.power_raw", "145.0"))
        assert sensor.native_value == 145.0
        assert sensor.get_diagnostics()["suppressed_since_last_publish"] == 0
        assert sensor.get_diagnostics()["total_suppressed_updates"] == 2
        assert sensor.get_diagnostics()["total_published_updates"] == 2
        assert sensor.async_write_ha_state.call_count == 2


def test_percentage_filtering() -> None:
    """Test percentage variation filtering when configured alone."""
    sensor = _create_test_sensor(
        DeadbandFilterOptions(percentage=5.0), source_id="sensor.power_raw"
    )
    now = datetime(2026, 9, 3, 12, 0, 0, tzinfo=UTC)

    with patch(
        "custom_components.deadband_filter.sensor.dt_util.utcnow", return_value=now
    ):
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "200.0"))
        assert sensor.native_value == 200.0
        assert sensor.async_write_ha_state.call_count == 1

        # 3% change -> suppressed
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "206.0"))
        assert sensor.native_value == 200.0
        assert sensor.async_write_ha_state.call_count == 1

        # 6% change -> published
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "212.0"))
        assert sensor.native_value == 212.0
        assert sensor.async_write_ha_state.call_count == 2


def test_mode_all_default_noise_floor_and_high_load_scaling() -> None:
    """Test default mode=all (AND / max(delta, %)) across low, zero, and high loads."""
    options = DeadbandFilterOptions(delta=15.0, percentage=5.0)
    assert options.mode == DEFAULT_MODE == MODE_ALL
    sensor = _create_test_sensor(options, source_id="sensor.power_raw")
    now = datetime(2026, 9, 3, 12, 0, 0, tzinfo=UTC)

    with patch(
        "custom_components.deadband_filter.sensor.dt_util.utcnow", return_value=now
    ):
        # Departure from 0 W requires delta (15 W)
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "0.0"))
        assert sensor.native_value == 0.0
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "5.0"))
        assert sensor.native_value == 0.0
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "20.0"))
        assert sensor.native_value == 20.0

        # Low load (20 W): +5 W is +25% (>= 5%) but < 15 W delta -> suppressed!
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "25.0"))
        assert sensor.native_value == 20.0

        # Jump to high load (3000 W) -> published
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "3000.0"))
        assert sensor.native_value == 3000.0

        # High load (3000 W): +40 W >= 15 W delta, but 1.33% < 5% -> suppressed!
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "3040.0"))
        assert sensor.native_value == 3000.0

        # High load (3000 W): +160 W >= 15 W AND 5.33% >= 5% -> published!
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "3160.0"))
        assert sensor.native_value == 3160.0


def test_mode_any_or_logic() -> None:
    """Test mode=any (OR / min(delta, %)) triggers when either threshold is met."""
    options = DeadbandFilterOptions(delta=200.0, percentage=10.0, mode=MODE_ANY)
    sensor = _create_test_sensor(options, source_id="sensor.power_raw")
    now = datetime(2026, 9, 3, 12, 0, 0, tzinfo=UTC)

    with patch(
        "custom_components.deadband_filter.sensor.dt_util.utcnow", return_value=now
    ):
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "100.0"))
        assert sensor.native_value == 100.0

        # +15 W (< 200 W) but +15% (>= 10%) -> published under mode=any
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "115.0"))
        assert sensor.native_value == 115.0

        # Jump to 5000 W
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "5000.0"))
        assert sensor.native_value == 5000.0

        # +250 W (>= 200 W) even though 5% (< 10%) -> published under mode=any
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "5250.0"))
        assert sensor.native_value == 5250.0


def test_heartbeat_timeout_and_active_timer_callback() -> None:
    """Test both passive heartbeat check and active async_call_later callback."""
    options = DeadbandFilterOptions(
        delta=50.0, percentage=10.0, mode=MODE_ALL, heartbeat=timedelta(minutes=5)
    )
    sensor = _create_test_sensor(options, source_id="sensor.power_raw")
    scheduled_callbacks: list = []

    def fake_call_later(_hass: object, _delay: float, action: object) -> MagicMock:
        scheduled_callbacks.append(action)
        return MagicMock()

    t0 = datetime(2026, 9, 3, 12, 0, 0, tzinfo=UTC)
    with (
        patch(
            "custom_components.deadband_filter.sensor.async_call_later",
            side_effect=fake_call_later,
        ),
        patch(
            "custom_components.deadband_filter.sensor.dt_util.utcnow", return_value=t0
        ),
    ):
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "100.0"))
        assert sensor.native_value == 100.0
        assert len(scheduled_callbacks) == 1

        # Active heartbeat fires while source drifted within deadband to 112.0
        sensor.hass.states.get.return_value = State("sensor.power_raw", "112.0")
        scheduled_callbacks[-1](t0 + timedelta(minutes=5))
        assert sensor.native_value == 112.0
        assert sensor.async_write_ha_state.call_count == 2

    # Passive heartbeat check on late event (even under mode=all, heartbeat is OR)
    t2 = t0 + timedelta(minutes=11)
    with (
        patch(
            "custom_components.deadband_filter.sensor.async_call_later",
            side_effect=fake_call_later,
        ),
        patch(
            "custom_components.deadband_filter.sensor.dt_util.utcnow", return_value=t2
        ),
    ):
        sensor._async_source_state_changed(_state_event("sensor.power_raw", "113.0"))
        assert sensor.native_value == 113.0


def test_non_finite_and_availability_transitions() -> None:
    """Test availability transitions, NaN/inf rejection, and no redundant writes."""
    sensor = _create_test_sensor(
        DeadbandFilterOptions(delta=10.0), source_id="sensor.voltage"
    )
    now = datetime(2026, 9, 3, 12, 0, 0, tzinfo=UTC)

    with patch(
        "custom_components.deadband_filter.sensor.dt_util.utcnow", return_value=now
    ):
        sensor._async_source_state_changed(_state_event("sensor.voltage", "230.0"))
        assert sensor.available is True
        assert sensor.native_value == 230.0
        assert sensor.async_write_ha_state.call_count == 1

        # NaN marks unavailable once
        sensor._async_source_state_changed(_state_event("sensor.voltage", "nan"))
        assert sensor.available is False
        assert sensor.native_value is None
        assert sensor.async_write_ha_state.call_count == 2

        # Repeated non-numeric/inf states while already unavailable do NOT rewrite
        sensor._async_source_state_changed(_state_event("sensor.voltage", "inf"))
        sensor._async_source_state_changed(_state_event("sensor.voltage", "error"))
        sensor._async_source_state_changed(
            _state_event("sensor.voltage", STATE_UNAVAILABLE)
        )
        assert sensor.available is False
        assert sensor.async_write_ha_state.call_count == 2

        # Recovery publishes immediately regardless of delta
        sensor._async_source_state_changed(_state_event("sensor.voltage", "231.0"))
        assert sensor.available is True
        assert sensor.native_value == 231.0
        assert sensor.async_write_ha_state.call_count == 3


def test_metadata_inheritance() -> None:
    """Test automatic inheritance of unit, device_class, state_class, and icon."""
    sensor = _create_test_sensor(
        DeadbandFilterOptions(delta=10.0, precision=1),
        source_id="sensor.temp_sensor",
    )
    now = datetime(2026, 9, 3, 12, 0, 0, tzinfo=UTC)

    with patch(
        "custom_components.deadband_filter.sensor.dt_util.utcnow", return_value=now
    ):
        sensor._async_source_state_changed(
            _state_event(
                "sensor.temp_sensor",
                "22.345",
                {
                    ATTR_UNIT_OF_MEASUREMENT: "°C",
                    ATTR_DEVICE_CLASS: "temperature",
                    ATTR_STATE_CLASS: "measurement",
                    ATTR_ICON: "mdi:thermometer",
                },
            )
        )

    assert sensor.native_unit_of_measurement == "°C"
    assert sensor.device_class == "temperature"
    assert sensor.state_class == "measurement"
    assert sensor.icon == "mdi:thermometer"
    assert sensor.native_value == 22.3
    assert sensor.extra_state_attributes == {CONF_SOURCE: "sensor.temp_sensor"}


@pytest.mark.asyncio
async def test_restore_state_prefers_native_sensor_data() -> None:
    """Test RestoreSensor restores native value/unit uncorrupted by UI conversion."""
    sensor = _create_test_sensor(
        DeadbandFilterOptions(delta=10.0, precision=1), source_id="sensor.power"
    )
    sensor.async_get_last_sensor_data = AsyncMock(
        return_value=SensorExtraStoredData(
            native_value=1234.56, native_unit_of_measurement="W"
        )
    )
    # Simulate UI display unit converted to kW in last_state
    last_state = State(
        "sensor.power_filtered",
        "1.23",
        attributes={
            ATTR_UNIT_OF_MEASUREMENT: "kW",
            ATTR_DEVICE_CLASS: "power",
            ATTR_STATE_CLASS: "measurement",
            ATTR_ICON: "mdi:flash",
        },
    )
    sensor.async_get_last_state = AsyncMock(return_value=last_state)

    await sensor._restore_state()

    assert sensor.native_value == 1234.6
    assert sensor.native_unit_of_measurement == "W"
    assert sensor.device_class == "power"
    assert sensor.state_class == "measurement"
    assert sensor.icon == "mdi:flash"


@pytest.mark.asyncio
async def test_restore_state_fallback_without_sensor_data() -> None:
    """Test state restoration falls back to last_state when sensor_data is None."""
    sensor = _create_test_sensor(
        DeadbandFilterOptions(delta=10.0, precision=1), source_id="sensor.power"
    )
    sensor.async_get_last_sensor_data = AsyncMock(return_value=None)
    sensor.async_get_last_state = AsyncMock(
        return_value=State(
            "sensor.power_filtered",
            "123.45",
            attributes={ATTR_UNIT_OF_MEASUREMENT: "W"},
        )
    )

    await sensor._restore_state()

    assert sensor.native_value == 123.5
    assert sensor.native_unit_of_measurement == "W"


@pytest.mark.asyncio
async def test_startup_unavailable_source_and_cleanup() -> None:
    """Test startup when source is unavailable and heartbeat cleanup on removal."""
    sensor = _create_test_sensor(
        DeadbandFilterOptions(delta=10.0, heartbeat=timedelta(minutes=5)),
        source_id="sensor.power",
    )
    sensor.hass.states.get.return_value = State("sensor.power", STATE_UNAVAILABLE)
    sensor.async_get_last_sensor_data = AsyncMock(return_value=None)
    sensor.async_get_last_state = AsyncMock(return_value=None)

    with patch(
        "custom_components.deadband_filter.sensor.async_track_state_change_event",
        return_value=MagicMock(),
    ):
        await sensor.async_added_to_hass()

    assert sensor.available is False
    assert sensor.native_value is None

    # Verify unknown source at startup leaves sensor unknown (native_value=None)
    sensor_unknown = _create_test_sensor(
        DeadbandFilterOptions(delta=10.0), source_id="sensor.power"
    )
    sensor_unknown.hass.states.get.return_value = State("sensor.power", STATE_UNKNOWN)
    sensor_unknown._initialize_from_source()
    assert sensor_unknown.native_value is None

    # Verify heartbeat cancel on removal
    unsub = MagicMock()
    sensor._heartbeat_unsub = unsub
    await sensor.async_will_remove_from_hass()
    unsub.assert_called_once()
    assert sensor._heartbeat_unsub is None


@pytest.mark.asyncio
async def test_async_setup_entry_and_platform() -> None:
    """Test async_setup_entry and async_setup_platform entity creation."""
    hass = MagicMock()
    hass.states.get.return_value = None

    entry = MagicMock()
    entry.entry_id = "entry_abc"
    entry.title = "Power Filtered"
    entry.data = {CONF_SOURCE: "sensor.power"}
    entry.options = {
        CONF_DELTA: 15.0,
        CONF_PERCENTAGE: 5.0,
        CONF_MODE: MODE_ALL,
        CONF_PRECISION: 1.0,
    }
    fake_device = MagicMock()
    added_entry: list = []
    with patch(
        "custom_components.deadband_filter.sensor.async_entity_id_to_device",
        return_value=fake_device,
    ) as mock_link:
        await async_setup_entry(hass, entry, added_entry.extend)

    mock_link.assert_called_once_with(hass, "sensor.power")
    assert len(added_entry) == 1
    assert added_entry[0].unique_id == "entry_abc"
    assert added_entry[0]._options.precision == 1
    assert added_entry[0].device_entry is fake_device
    assert entry.runtime_data is added_entry[0]

    added_yaml: list = []
    with (
        patch(
            "custom_components.deadband_filter.sensor.async_setup_reload_service",
            new=AsyncMock(),
        ) as mock_reload,
        patch(
            "custom_components.deadband_filter.sensor.async_entity_id_to_device",
            return_value=fake_device,
        ) as mock_yaml_link,
    ):
        await async_setup_platform(
            hass,
            {
                CONF_SOURCE: "sensor.power",
                CONF_DELTA: 20.0,
                CONF_MODE: MODE_ANY,
            },
            added_yaml.extend,
        )
    mock_reload.assert_awaited_once()
    mock_yaml_link.assert_not_called()
    assert len(added_yaml) == 1
    assert added_yaml[0].unique_id is None
    assert added_yaml[0].device_entry is None
    assert added_yaml[0]._options.mode == MODE_ANY
