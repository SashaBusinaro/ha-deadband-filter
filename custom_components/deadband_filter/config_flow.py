"""Adds config flow for Deadband Filter."""

import math
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import selector

from .const import (
    CONF_DELTA,
    CONF_HEARTBEAT,
    CONF_MODE,
    CONF_PERCENTAGE,
    CONF_PRECISION,
    CONF_SOURCE,
    DEFAULT_MODE,
    DOMAIN,
    MAX_PRECISION,
    MIN_PRECISION,
    MODE_ALL,
    MODE_ANY,
    VALID_MODES,
)
from .helpers import resolve_default_name

MAX_PERCENTAGE = 1000


def _validate_positive_number(value: Any) -> float | None:
    """Return a positive finite float, or None if invalid."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or value <= 0
    ):
        return None
    return float(value)


def _validate_heartbeat(
    heartbeat: Any,
    errors: dict[str, str],
    options_data: dict[str, Any],
) -> None:
    """Validate heartbeat input and store positive values in options_data."""
    if isinstance(heartbeat, dict):
        try:
            td = cv.time_period_dict(heartbeat)
        except vol.Invalid, TypeError:
            errors[CONF_HEARTBEAT] = "invalid_heartbeat"
            return

        total_seconds = td.total_seconds()
        if total_seconds < 0:
            errors[CONF_HEARTBEAT] = "invalid_heartbeat"
        elif total_seconds > 0:
            options_data[CONF_HEARTBEAT] = heartbeat
        return

    if isinstance(heartbeat, bool) or not isinstance(heartbeat, int | float):
        errors[CONF_HEARTBEAT] = "invalid_heartbeat"
        return

    if not math.isfinite(heartbeat) or heartbeat <= 0:
        errors[CONF_HEARTBEAT] = "invalid_heartbeat"
        return

    options_data[CONF_HEARTBEAT] = heartbeat


def _validate_precision(
    precision: Any,
    errors: dict[str, str],
    options_data: dict[str, Any],
) -> None:
    """Validate decimal precision and coerce selector float values to int."""
    if (
        isinstance(precision, bool)
        or not isinstance(precision, int | float)
        or not math.isfinite(precision)
        or precision < MIN_PRECISION
        or precision > MAX_PRECISION
        or int(precision) != precision
    ):
        errors[CONF_PRECISION] = "invalid_precision"
        return

    options_data[CONF_PRECISION] = int(precision)


def _validate_criteria(
    user_input: dict[str, Any],
) -> tuple[dict[str, str], dict[str, Any]]:
    """Validate user configuration inputs and return (errors, options_data)."""
    errors: dict[str, str] = {}
    options_data: dict[str, Any] = {}

    if (delta := user_input.get(CONF_DELTA)) is not None:
        validated_delta = _validate_positive_number(delta)
        if validated_delta is None:
            errors[CONF_DELTA] = "invalid_delta"
        else:
            options_data[CONF_DELTA] = validated_delta

    if (percentage := user_input.get(CONF_PERCENTAGE)) is not None:
        validated_pct = _validate_positive_number(percentage)
        if validated_pct is None:
            errors[CONF_PERCENTAGE] = "invalid_percentage"
        else:
            options_data[CONF_PERCENTAGE] = validated_pct

    mode = user_input.get(CONF_MODE, DEFAULT_MODE)
    options_data[CONF_MODE] = mode if mode in VALID_MODES else DEFAULT_MODE

    if (heartbeat := user_input.get(CONF_HEARTBEAT)) is not None:
        _validate_heartbeat(heartbeat, errors, options_data)

    if (precision := user_input.get(CONF_PRECISION)) is not None:
        _validate_precision(precision, errors, options_data)

    if (
        not errors
        and CONF_DELTA not in options_data
        and CONF_PERCENTAGE not in options_data
        and CONF_HEARTBEAT not in options_data
    ):
        errors["base"] = "no_filter_criteria"

    return errors, options_data


def _options_schema_fields() -> dict[vol.Marker, Any]:
    """Return shared voluptuous schema fields for filter options."""
    return {
        vol.Optional(CONF_DELTA): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                step="any",
                mode=selector.NumberSelectorMode.BOX,
            ),
        ),
        vol.Optional(CONF_PERCENTAGE): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=MAX_PERCENTAGE,
                step="any",
                unit_of_measurement="%",
                mode=selector.NumberSelectorMode.BOX,
            ),
        ),
        vol.Optional(CONF_MODE, default=DEFAULT_MODE): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[MODE_ALL, MODE_ANY],
                mode=selector.SelectSelectorMode.DROPDOWN,
                translation_key=CONF_MODE,
            ),
        ),
        vol.Optional(CONF_HEARTBEAT): selector.DurationSelector(
            selector.DurationSelectorConfig(enable_day=False),
        ),
        vol.Optional(CONF_PRECISION): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=MIN_PRECISION,
                max=MAX_PRECISION,
                step=1,
                mode=selector.NumberSelectorMode.BOX,
            ),
        ),
    }


class DeadbandFilterConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for Deadband Filter."""

    VERSION = 1

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle a flow initialized by the user."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors, options_data = _validate_criteria(user_input)
            if not errors:
                source = user_input[CONF_SOURCE]
                await self.async_set_unique_id(f"{source}_deadband_filtered")
                self._abort_if_unique_id_configured()

                raw_name = user_input.get(CONF_NAME)
                title = (
                    raw_name.strip()
                    if isinstance(raw_name, str) and raw_name.strip()
                    else resolve_default_name(self.hass, source)
                )

                return self.async_create_entry(
                    title=title,
                    data={CONF_SOURCE: source},
                    options=options_data,
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_SOURCE): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor"),
                ),
                vol.Optional(CONF_NAME): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT),
                ),
                **_options_schema_fields(),
            }
        )
        if user_input is not None:
            schema = self.add_suggested_values_to_schema(schema, user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        _config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Get the options flow for this handler."""
        return DeadbandFilterOptionsFlow()


class DeadbandFilterOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow for Deadband Filter."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors, options_data = _validate_criteria(user_input)
            if not errors:
                return self.async_create_entry(title="", data=options_data)

        suggested_values = (
            user_input if user_input is not None else dict(self.config_entry.options)
        )
        schema = self.add_suggested_values_to_schema(
            vol.Schema(_options_schema_fields()),
            suggested_values,
        )

        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            errors=errors,
        )
