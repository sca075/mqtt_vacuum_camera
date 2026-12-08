"""
Contract the handler mixins expect from the ValetudoConnector.
Last Updated on version: 2025.10.0
"""

from typing import TYPE_CHECKING

from .models import (
    ConfigData,
    ConnectorData,
    MQTTData,
    PkohelrsData,
    RRMData,
)


class HandlersHost:
    """
    Declare the attributes and methods the handler mixins use.

    The handler mixins are mixed into ValetudoConnector, which creates the
    attributes in its __init__ and implements the methods. Nothing here is
    assigned or defined at runtime: the annotations only let linters and type
    checkers resolve ``self`` inside the mixins.
    """

    config: ConfigData
    connector_data: ConnectorData
    mqtt_data: MQTTData
    rrm_data: RRMData
    pkohelrs_data: PkohelrsData

    if TYPE_CHECKING:

        async def async_handle_start_command(self, msg) -> None: ...

        async def async_fire_event_restart_camera(
            self, event_text: str = "event_vacuum_start", data: str = ""
        ) -> None: ...

        async def publish_to_broker(
            self, cust_topic: str, cust_payload: dict, retain: bool = False
        ) -> None: ...

        async def _hypfer_handle_valetudo_events(self, events) -> None: ...
