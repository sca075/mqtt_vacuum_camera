"""
Data containers used by the ValetudoConnector.
Last Updated on version: 2025.10.0
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List

from homeassistant.core import HomeAssistant


def _str_to_bool(value: Any) -> bool:
    """
    Convert string or other value to boolean.
    Handles MQTT string boolean values like "true"/"false".

    Args:
        value: Value to convert (can be str, bool, int, etc.)

    Returns:
        bool: Converted boolean value
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ("true", "1", "on", "yes")
    # For non-string, non-bool values (int, etc.), use truthiness
    return value != 0 if isinstance(value, (int, float)) else False


# Data containers (each with ≤7 attributes)
@dataclass
class RRMData:
    """Class for RRM data."""

    rrm_json: Any = None
    rrm_destinations: Any = None
    mqtt_vac_re_stat: Any = None
    rrm_active_segments: List[Any] = field(default_factory=list)
    rrm_attributes: Any = None
    rrm_command: str = ""


@dataclass
class MQTTData:
    """Class for MQTT data."""

    mqtt_vac_stat: str = ""
    mqtt_segments: Dict[Any, Any] = field(default_factory=dict)
    mqtt_vac_connect_state: str = "disconnected"
    mqtt_vac_battery_level: Any = None
    mqtt_vac_err: Any = None
    img_payload: Any = None
    mop_attached: bool = False
    dustbin_attached: bool = False
    watertank_attached: bool = False
    operation_mode: str = ""
    water_usage: str = ""
    dock_status: str = ""
    valetudo_events: Dict[Any, Any] = field(default_factory=dict)


@dataclass
class PkohelrsData:
    """Class for Pkohelrs data."""

    maploader_map: Any = None
    state: Any = None


@dataclass
class ConnectorData:
    """Class for connector data."""

    hass: HomeAssistant
    unsubscribe_handlers: List[Any] = field(default_factory=list)
    ignore_data: bool = False
    rcv_topic: Any = None
    data_in: bool = False
    file_name: str = ""
    room_store: Any = None


@dataclass
class ConnectorPayload:
    """Class for connector data."""

    processing_in_progress: bool = False
    previous_vacuum_state: str = ""


@dataclass
class ConfigData:
    """Class for config data."""

    mqtt_topic: str
    command_topic: str
    mqtt_hass_vacuum: str
    is_rrm: bool = False
    do_it_once: bool = True
    shared: Any = None
