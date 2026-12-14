"""Constants for deadband_filter."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "deadband_filter"

CONF_SOURCE = "source"
CONF_DELTA = "delta"
CONF_PERCENTAGE = "percentage"
CONF_MODE = "mode"
CONF_HEARTBEAT = "heartbeat"
CONF_PRECISION = "precision"

MODE_ALL = "all"
MODE_ANY = "any"
VALID_MODES: tuple[str, ...] = (MODE_ALL, MODE_ANY)
DEFAULT_MODE = MODE_ALL

MIN_PRECISION = 0
MAX_PRECISION = 10

DEFAULT_NAME_SUFFIX = "Filtered"
