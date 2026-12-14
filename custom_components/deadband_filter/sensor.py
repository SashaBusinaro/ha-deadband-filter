"""Sensor platform for deadband_filter."""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.components.sensor import (
    ATTR_STATE_CLASS,
    RestoreSensor,
)
from homeassistant.components.sensor import (
    PLATFORM_SCHEMA as SENSOR_PLATFORM_SCHEMA,
)
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_ICON,
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_NAME,
    CONF_UNIQUE_ID,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    Platform,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device import async_entity_id_to_device
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.reload import async_setup_reload_service
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DELTA,
    CONF_HEARTBEAT,
    CONF_MODE,
    CONF_PERCENTAGE,
    CONF_PRECISION,
    CONF_SOURCE,
    DEFAULT_MODE,
    DOMAIN,
    LOGGER,
    MAX_PRECISION,
    MIN_PRECISION,
    MODE_ANY,
    VALID_MODES,
)
from .helpers import parse_finite_float, resolve_default_name

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.helpers.entity_platform import (
        AddConfigEntryEntitiesCallback,
        AddEntitiesCallback,
    )
    from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

PERCENTAGE_SCALE = 100.0
MIN_HEARTBEAT_DELAY_SECONDS = 0.1


def _positive_finite_float(value: Any) -> float:
    """Validate that a YAML threshold is a positive finite float."""
    if isinstance(value, bool):
        msg = "Threshold must be a positive number"
        raise vol.Invalid(msg)
    try:
        parsed = float(value)
    except (ValueError, TypeError) as err:
        msg = "Threshold must be a positive number"
        raise vol.Invalid(msg) from err
    if not math.isfinite(parsed) or parsed <= 0:
        msg = "Threshold must be greater than 0"
        raise vol.Invalid(msg)
    return parsed


def _positive_heartbeat(value: Any) -> timedelta:
    """Validate that a YAML heartbeat duration is strictly positive."""
    td = cv.time_period(value)
    if td <= timedelta(0):
        msg = "Heartbeat must be greater than 0"
        raise vol.Invalid(msg)
    return td


def _valid_precision(value: Any) -> int:
    """Validate that a YAML precision value is an integer between 0 and 10."""
    if isinstance(value, bool):
        msg = "Precision must be an integer between 0 and 10"
        raise vol.Invalid(msg)
    try:
        numeric = float(value)
    except (ValueError, TypeError) as err:
        msg = "Precision must be an integer between 0 and 10"
        raise vol.Invalid(msg) from err
    if (
        not math.isfinite(numeric)
        or int(numeric) != numeric
        or numeric < MIN_PRECISION
        or numeric > MAX_PRECISION
    ):
        msg = "Precision must be an integer between 0 and 10"
        raise vol.Invalid(msg)
    return int(numeric)


PLATFORM_SCHEMA = vol.All(
    SENSOR_PLATFORM_SCHEMA.extend(
        {
            vol.Required(CONF_SOURCE): cv.entity_id,
            vol.Optional(CONF_NAME): cv.string,
            vol.Optional(CONF_UNIQUE_ID): cv.string,
            vol.Optional(CONF_DELTA): _positive_finite_float,
            vol.Optional(CONF_PERCENTAGE): _positive_finite_float,
            vol.Optional(CONF_MODE, default=DEFAULT_MODE): vol.In(VALID_MODES),
            vol.Optional(CONF_HEARTBEAT): _positive_heartbeat,
            vol.Optional(CONF_PRECISION): _valid_precision,
        }
    ),
    cv.has_at_least_one_key(CONF_DELTA, CONF_PERCENTAGE, CONF_HEARTBEAT),
)


@dataclass(frozen=True)
class DeadbandFilterOptions:
    """Options for deadband filter."""

    delta: float | None = None
    percentage: float | None = None
    mode: str = DEFAULT_MODE
    heartbeat: timedelta | None = None
    precision: int | None = None

    def __post_init__(self) -> None:
        """Normalize precision to int if provided as a float."""
        if self.precision is not None and isinstance(self.precision, float):
            object.__setattr__(self, "precision", int(self.precision))


def _parse_heartbeat(heartbeat_val: Any) -> timedelta | None:
    """Parse heartbeat value into timedelta."""
    if heartbeat_val is None:
        return None
    if isinstance(heartbeat_val, timedelta):
        return heartbeat_val
    if isinstance(heartbeat_val, int | float) and not isinstance(heartbeat_val, bool):
        return timedelta(seconds=heartbeat_val)
    if isinstance(heartbeat_val, dict):
        return cv.time_period_dict(heartbeat_val)
    if isinstance(heartbeat_val, str):
        return cv.time_period(heartbeat_val)
    return None


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    _discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the deadband_filter sensor from YAML."""
    await async_setup_reload_service(hass, DOMAIN, [Platform.SENSOR])

    source = config[CONF_SOURCE]
    name = config.get(CONF_NAME)
    unique_id = config.get(CONF_UNIQUE_ID)
    options = DeadbandFilterOptions(
        delta=config.get(CONF_DELTA),
        percentage=config.get(CONF_PERCENTAGE),
        mode=config.get(CONF_MODE, DEFAULT_MODE),
        heartbeat=_parse_heartbeat(config.get(CONF_HEARTBEAT)),
        precision=config.get(CONF_PRECISION),
    )

    async_add_entities(
        [
            DeadbandFilterSensor(
                hass=hass,
                source_entity_id=source,
                custom_name=name,
                unique_id=unique_id,
                options=options,
            )
        ]
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up deadband_filter sensor from config entry."""
    source = entry.data[CONF_SOURCE]
    opts = entry.options
    raw_precision = opts.get(CONF_PRECISION)
    precision = int(raw_precision) if raw_precision is not None else None

    options = DeadbandFilterOptions(
        delta=opts.get(CONF_DELTA),
        percentage=opts.get(CONF_PERCENTAGE),
        mode=opts.get(CONF_MODE, DEFAULT_MODE),
        heartbeat=_parse_heartbeat(opts.get(CONF_HEARTBEAT)),
        precision=precision,
    )

    sensor = DeadbandFilterSensor(
        hass=hass,
        source_entity_id=source,
        custom_name=entry.title or None,
        unique_id=entry.entry_id,
        options=options,
    )
    entry.runtime_data = sensor
    async_add_entities([sensor])


class DeadbandFilterSensor(RestoreSensor):
    """Deadband filter sensor entity."""

    _attr_should_poll = False

    def __init__(
        self,
        hass: HomeAssistant,
        source_entity_id: str,
        custom_name: str | None,
        unique_id: str | None,
        options: DeadbandFilterOptions,
    ) -> None:
        """Initialize the deadband filter sensor."""
        self.hass = hass
        self._source_entity_id = source_entity_id
        self._options = options

        self._last_published_value: float | None = None
        self._last_published_time: datetime | None = None
        self._heartbeat_unsub: CALLBACK_TYPE | None = None
        self._suppressed_since_last_publish = 0
        self._total_suppressed = 0
        self._total_published = 0

        self._attr_available = True
        self._attr_native_unit_of_measurement = None
        self._attr_device_class = None
        self._attr_state_class = None
        self._attr_icon = None
        self._attr_unique_id = unique_id
        self._attr_extra_state_attributes = {CONF_SOURCE: source_entity_id}
        self._attr_name = custom_name or resolve_default_name(hass, source_entity_id)

        try:
            self.device_entry = async_entity_id_to_device(hass, source_entity_id)
        except KeyError, AttributeError, RuntimeError:
            self.device_entry = None

    def _apply_precision(self, value: float) -> float:
        """Round value according to configured decimal precision."""
        if self._options.precision is not None:
            return round(value, self._options.precision)
        return value

    async def async_added_to_hass(self) -> None:
        """Handle entity added to Home Assistant."""
        await super().async_added_to_hass()

        await self._restore_state()
        self._initialize_from_source()
        self._start_heartbeat()

        self.async_on_remove(
            async_track_state_change_event(
                self.hass,
                [self._source_entity_id],
                self._async_source_state_changed,
            )
        )

    async def _restore_state(self) -> None:
        """Restore previously saved native state and metadata."""
        sensor_data = await self.async_get_last_sensor_data()
        last_state = await self.async_get_last_state()

        restored_val: float | None = None
        if sensor_data is not None:
            if (
                sensor_data.native_unit_of_measurement
                and not self._attr_native_unit_of_measurement
            ):
                self._attr_native_unit_of_measurement = (
                    sensor_data.native_unit_of_measurement
                )
            restored_val = parse_finite_float(sensor_data.native_value)

        if (
            restored_val is None
            and last_state is not None
            and last_state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        ):
            restored_val = parse_finite_float(last_state.state)

        if restored_val is not None:
            restored_val = self._apply_precision(restored_val)
            self._last_published_value = restored_val
            self._attr_native_value = restored_val
            self._last_published_time = (
                last_state.last_updated if last_state else dt_util.utcnow()
            )
            LOGGER.debug(
                "Restored %s from previous state: %s",
                self._source_entity_id,
                restored_val,
            )

        if last_state is not None:
            attrs = last_state.attributes
            if not self.native_unit_of_measurement:
                self._attr_native_unit_of_measurement = attrs.get(
                    ATTR_UNIT_OF_MEASUREMENT
                )
            if not self.device_class:
                self._attr_device_class = attrs.get(ATTR_DEVICE_CLASS)
            if not self.state_class:
                self._attr_state_class = attrs.get(ATTR_STATE_CLASS)
            if not self.icon:
                self._attr_icon = attrs.get(ATTR_ICON)

    def _initialize_from_source(self) -> None:
        """Sync metadata and initial value from source state if available."""
        source_state = self.hass.states.get(self._source_entity_id)
        if source_state is None:
            return

        self._sync_metadata(source_state)
        if source_state.state == STATE_UNAVAILABLE:
            self._attr_available = False
            self._attr_native_value = None
            return
        if source_state.state == STATE_UNKNOWN:
            return

        val = parse_finite_float(source_state.state)
        if val is None:
            self._attr_available = False
            self._attr_native_value = None
            return

        self._attr_available = True
        val = self._apply_precision(val)
        now = dt_util.utcnow()
        if self._last_published_value is None or self._should_publish(val, now):
            self._attr_native_value = val
            self._last_published_value = val
            self._last_published_time = now

    def _start_heartbeat(self) -> None:
        """Start heartbeat timer on startup if applicable."""
        if (
            not self._attr_available
            or self._options.heartbeat is None
            or self._last_published_value is None
        ):
            return

        if self._last_published_time:
            elapsed = dt_util.utcnow() - self._last_published_time
            remaining = self._options.heartbeat - elapsed
            delay = max(0.0, remaining.total_seconds())
            self._schedule_heartbeat(delay)
        else:
            self._schedule_heartbeat(self._options.heartbeat.total_seconds())

    async def async_will_remove_from_hass(self) -> None:
        """Cancel heartbeat timer when removing."""
        self._cancel_heartbeat()
        await super().async_will_remove_from_hass()

    def _sync_metadata(self, state: State) -> None:
        """Sync metadata attributes from source state."""
        attrs = state.attributes
        if (unit := attrs.get(ATTR_UNIT_OF_MEASUREMENT)) is not None:
            self._attr_native_unit_of_measurement = unit
        if (dev_class := attrs.get(ATTR_DEVICE_CLASS)) is not None:
            self._attr_device_class = dev_class
        if (state_class := attrs.get(ATTR_STATE_CLASS)) is not None:
            self._attr_state_class = state_class
        if (icon := attrs.get(ATTR_ICON)) is not None:
            self._attr_icon = icon

    def _mark_unavailable(self, reason: str) -> None:
        """Mark sensor unavailable and write state if it was available."""
        if self._attr_available:
            self._attr_available = False
            self._attr_native_value = None
            self._cancel_heartbeat()
            LOGGER.debug(
                "Source %s became unavailable (%s); marking %s unavailable",
                self._source_entity_id,
                reason,
                self.entity_id,
            )
            self.async_write_ha_state()

    @callback
    def _async_source_state_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle state changes of the source entity."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return

        self._sync_metadata(new_state)

        if new_state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            self._mark_unavailable(new_state.state)
            return

        current_val = parse_finite_float(new_state.state)
        if current_val is None:
            self._mark_unavailable(f"non-numeric state {new_state.state!r}")
            return

        was_unavailable = not self._attr_available
        self._attr_available = True
        current_val = self._apply_precision(current_val)
        now = dt_util.utcnow()

        if (
            was_unavailable
            or self._last_published_value is None
            or self._should_publish(current_val, now)
        ):
            self._publish_value(current_val, now)
        else:
            self._suppressed_since_last_publish += 1
            self._total_suppressed += 1

    def _should_publish(self, current_val: float, now: datetime) -> bool:
        """Check if update criteria (heartbeat or value thresholds) are met."""
        last_val = self._last_published_value
        if last_val is None:
            return True

        # 1. Heartbeat timeout (always evaluated in OR with value thresholds)
        if (
            self._options.heartbeat is not None
            and self._last_published_time is not None
            and (now - self._last_published_time) >= self._options.heartbeat
        ):
            return True

        # 2. Value thresholds (delta and/or percentage)
        diff = abs(current_val - last_val)
        criteria_results: list[bool] = []

        if self._options.delta is not None:
            criteria_results.append(diff >= self._options.delta)

        if self._options.percentage is not None:
            if abs(last_val) > 0:
                diff_pct = (diff / abs(last_val)) * PERCENTAGE_SCALE
                criteria_results.append(diff_pct >= self._options.percentage)
            else:
                criteria_results.append(diff > 0)

        if not criteria_results:
            return False

        if self._options.mode == MODE_ANY:
            return any(criteria_results)
        return all(criteria_results)

    def _publish_value(self, val: float, now: datetime) -> None:
        """Publish new value and reset heartbeat and suppression counter."""
        suppressed = self._suppressed_since_last_publish
        self._attr_native_value = val
        self._last_published_value = val
        self._last_published_time = now
        self._suppressed_since_last_publish = 0
        self._total_published += 1
        LOGGER.debug(
            "Publishing %s for %s (suppressed %d updates)",
            val,
            self._source_entity_id,
            suppressed,
        )
        if self._options.heartbeat is not None:
            self._schedule_heartbeat(self._options.heartbeat.total_seconds())
        self.async_write_ha_state()

    def _schedule_heartbeat(self, delay: float) -> None:
        """Schedule the next heartbeat timer."""
        self._cancel_heartbeat()

        @callback
        def _async_heartbeat_fired(_now: datetime) -> None:
            """Publish the current value on heartbeat timeout."""
            self._heartbeat_unsub = None
            if not self.hass.is_running:
                return

            source_state = self.hass.states.get(self._source_entity_id)
            now = dt_util.utcnow()
            if source_state and source_state.state not in (
                STATE_UNAVAILABLE,
                STATE_UNKNOWN,
            ):
                val = parse_finite_float(source_state.state)
                if val is not None:
                    self._publish_value(self._apply_precision(val), now)
                    return

            if self._last_published_value is not None and self._attr_available:
                self._publish_value(self._last_published_value, now)

        self._heartbeat_unsub = async_call_later(
            self.hass,
            max(MIN_HEARTBEAT_DELAY_SECONDS, delay),
            _async_heartbeat_fired,
        )

    def _cancel_heartbeat(self) -> None:
        """Cancel any scheduled heartbeat timer."""
        if self._heartbeat_unsub:
            self._heartbeat_unsub()
            self._heartbeat_unsub = None

    def get_diagnostics(self) -> dict[str, Any]:
        """Return internal runtime diagnostics without polluting state attributes."""
        return {
            "source": self._source_entity_id,
            "options": {
                CONF_DELTA: self._options.delta,
                CONF_PERCENTAGE: self._options.percentage,
                CONF_MODE: self._options.mode,
                "heartbeat_seconds": (
                    self._options.heartbeat.total_seconds()
                    if self._options.heartbeat is not None
                    else None
                ),
                CONF_PRECISION: self._options.precision,
            },
            "available": self._attr_available,
            "native_value": self._attr_native_value,
            "native_unit_of_measurement": self._attr_native_unit_of_measurement,
            "last_published_value": self._last_published_value,
            "last_published_time": (
                self._last_published_time.isoformat()
                if self._last_published_time
                else None
            ),
            "suppressed_since_last_publish": self._suppressed_since_last_publish,
            "total_suppressed_updates": self._total_suppressed,
            "total_published_updates": self._total_published,
        }
