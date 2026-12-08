"""
Rand256 (Valetudo RE) MQTT handlers for the ValetudoConnector.
Last Updated on version: 2025.10.0
"""

import json

from ...const import LOGGER
from .handlers_host import HandlersHost
from .routing import (
    TopicRoute,
    async_decode_mqtt_payload,
)


class Rand256HandlersMixin(HandlersHost):
    """
    Handlers and topic routes for Rand256 vacuums.

    Mixed into ValetudoConnector, it relies on the connector attributes and
    methods declared in HandlersHost (config, connector_data, mqtt_data,
    rrm_data, publish_to_broker, async_handle_start_command).
    """

    def _rand256_routes(self) -> list[TopicRoute]:
        """Return the topic routes used by Rand256 vacuums."""
        base = self.config.mqtt_topic
        return [
            TopicRoute(
                f"{base}/map_data", self._rand256_handle_image_payload, raw_payload=True
            ),
            TopicRoute(f"{base}/state", self.rand256_handle_statuses),
            TopicRoute(f"{base}/custom_command", self.rrm_handle_active_segments),
            TopicRoute(f"{base}/destinations", self.rand256_handle_destinations),
            TopicRoute(
                f"{base}/attributes", self._rand256_handle_attributes, decode=True
            ),
            TopicRoute(self.rrm_data.rrm_command, self.async_handle_start_command),
        ]

    async def _rand256_handle_image_payload(self, msg) -> None:
        """Handle Rand256 image payload."""
        self.mqtt_data.img_payload = [msg, "Rand256"]
        if self.mqtt_data.mqtt_vac_connect_state == "disconnected":
            self.mqtt_data.mqtt_vac_connect_state = "ready"
        self.connector_data.data_in = True
        self.connector_data.ignore_data = False
        if self.config.do_it_once:
            await self.publish_to_broker(
                f"{self.config.mqtt_topic}/custom_command",
                {"command": "get_destinations"},
            )
            self.config.do_it_once = False

    async def rand256_handle_statuses(self, msg) -> None:
        """Handle Rand256 statuses."""
        temp_payload = msg.payload
        if temp_payload:
            tmp_data = json.loads(temp_payload)
            self.rrm_data.mqtt_vac_re_stat = tmp_data.get("state", None)
            self.mqtt_data.mqtt_vac_battery_level = tmp_data.get("battery_level", None)
            if (
                self.mqtt_data.mqtt_vac_stat != "docked"
                or int(self.mqtt_data.mqtt_vac_battery_level) <= 100
            ):
                self.connector_data.data_in = True
                self.config.is_rrm = True

    async def rand256_handle_destinations(self, msg) -> None:
        """Handle Rand256 destinations."""
        tmp_data = await async_decode_mqtt_payload(msg)
        self.rrm_data.rrm_destinations = tmp_data
        if "rooms" in tmp_data:
            rooms_data = {
                str(room["id"]): room["name"].strip("#") for room in tmp_data["rooms"]
            }
            self.connector_data.room_store.set_rooms(rooms_data)

    async def rrm_handle_active_segments(self, msg) -> None:
        """Handle Rand256 active segments."""
        command_status = await async_decode_mqtt_payload(msg)
        if command_status.get("command", None) == "segmented_cleanup":
            segment_ids = command_status.get("segment_ids", [])
            room_id_to_index = {
                room_id: idx for idx, room_id in enumerate(self.config.shared.map_rooms)
            }
            rrm_active_segments = [0] * len(self.config.shared.map_rooms)
            for segment_id in segment_ids:
                room_index = room_id_to_index.get(segment_id)
                if room_index is not None:
                    rrm_active_segments[room_index] = 1
            self.config.shared.rand256_active_zone = rrm_active_segments

    async def _rand256_handle_attributes(self, attributes) -> None:
        """Handle Rand256 attributes and the last run error description."""
        self.rrm_data.rrm_attributes = attributes
        try:
            self.mqtt_data.mqtt_vac_err = self.rrm_data.rrm_attributes.get(
                "last_run_stats", {}
            ).get("errorDescription", None)
        except AttributeError:
            LOGGER.debug("Error in getting last_run_stats")
