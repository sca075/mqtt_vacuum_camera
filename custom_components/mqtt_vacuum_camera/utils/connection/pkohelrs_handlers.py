"""
Pkohelrs Maploader MQTT handlers for the ValetudoConnector.
Last Updated on version: 2025.10.0
"""

from .handlers_host import HandlersHost
from .routing import (
    TopicRoute,
    async_decode_mqtt_payload,
)


class PkohelrsHandlersMixin(HandlersHost):
    """
    Handlers and topic routes for the Pkohelrs Maploader (Hypfer vacuums).

    Mixed into ValetudoConnector, it relies on the connector attributes and
    methods declared in HandlersHost (config, pkohelrs_data,
    async_fire_event_restart_camera).
    """

    def _pkohelrs_routes(self) -> list[TopicRoute]:
        """Return the topic routes used by the Pkohelrs Maploader."""
        base = self.config.mqtt_topic
        return [
            TopicRoute(f"{base}/maploader/map", self._handle_pkohelrs_maploader_map),
            TopicRoute(
                f"{base}/maploader/status", self._handle_pkohelrs_maploader_state
            ),
        ]

    async def _handle_pkohelrs_maploader_map(self, msg) -> None:
        """Handle Pkohelrs Maploader map payload."""
        self.pkohelrs_data.maploader_map = await async_decode_mqtt_payload(msg)

    async def _handle_pkohelrs_maploader_state(self, msg) -> None:
        """Handle Pkohelrs maploader state and possibly restart camera."""
        new_state = await async_decode_mqtt_payload(msg)
        if self.pkohelrs_data.state == "loading_map" and new_state == "idle":
            await self.async_fire_event_restart_camera(data=str(msg.payload))
        self.pkohelrs_data.state = new_state
