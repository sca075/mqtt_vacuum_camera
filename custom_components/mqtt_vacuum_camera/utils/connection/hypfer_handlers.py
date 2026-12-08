"""
Hypfer (Valetudo) MQTT handlers for the ValetudoConnector.
Last Updated on version: 2025.10.0
"""

from .handlers_host import HandlersHost
from .models import _str_to_bool
from .routing import (
    TopicRoute,
    async_decode_mqtt_payload,
)


class HypferHandlersMixin(HandlersHost):
    """
    Handlers and topic routes for Hypfer vacuums.

    Mixed into ValetudoConnector, it relies on the connector attributes
    declared in HandlersHost (config, connector_data, mqtt_data).
    """

    def _hypfer_routes(self) -> list[TopicRoute]:
        """Return the topic routes used by Hypfer vacuums."""
        base = self.config.mqtt_topic
        return [
            TopicRoute(
                f"{base}/MapData/map-data",
                self._hypfer_handle_image_data,
                raw_payload=True,
            ),
            TopicRoute(f"{base}/MapData/segments", self._hypfer_handle_map_segments),
            TopicRoute(
                f"{base}/StatusStateAttribute/status",
                self._hypfer_handle_status_payload,
                decode=True,
            ),
            TopicRoute(
                f"{base}/$state", self._hypfer_handle_connect_state, decode=True
            ),
            TopicRoute(
                f"{base}/StatusStateAttribute/error_description",
                self._hypfer_handle_errors,
                decode=True,
            ),
            TopicRoute(
                f"{base}/BatteryStateAttribute/level",
                self._hypfer_handle_battery_level,
                decode=True,
            ),
            TopicRoute(
                f"{base}/AttachmentStateAttribute/mop",
                self._hypfer_handle_mop_attachment,
                decode=True,
            ),
            TopicRoute(
                f"{base}/AttachmentStateAttribute/dustbin",
                self._hypfer_handle_dustbin_attachment,
                decode=True,
            ),
            TopicRoute(
                f"{base}/AttachmentStateAttribute/watertank",
                self._hypfer_handle_watertank_attachment,
                decode=True,
            ),
            TopicRoute(
                f"{base}/OperationModeControlCapability/preset",
                self._hypfer_handle_operation_mode,
                decode=True,
            ),
            TopicRoute(
                f"{base}/WaterUsageControlCapability/preset",
                self._hypfer_handle_water_usage,
                decode=True,
            ),
            TopicRoute(
                f"{base}/DockStatusStateAttribute/status",
                self._hypfer_handle_dock_status,
                decode=True,
            ),
            TopicRoute(
                f"{base}/ValetudoEvents/valetudo_events",
                self._hypfer_handle_valetudo_events,
                decode=True,
            ),
        ]

    async def _hypfer_handle_image_data(self, msg) -> None:
        """Handle new Hypfer image data."""
        if self.connector_data.ignore_data:
            return
        self.mqtt_data.img_payload = [msg, "Hypfer"]
        self.connector_data.data_in = True
        self.connector_data.ignore_data = False

    async def _hypfer_handle_status_payload(self, state) -> None:
        """Handle Hypfer status payload."""
        if state:
            self.mqtt_data.mqtt_vac_stat = state
            if self.mqtt_data.mqtt_vac_stat != "docked":
                self.connector_data.ignore_data = False

    async def _hypfer_handle_connect_state(self, connect_state) -> None:
        """Handle Hypfer connect state."""
        if connect_state:
            self.mqtt_data.mqtt_vac_connect_state = connect_state
        await self.is_disconnect_vacuum()

    async def is_disconnect_vacuum(self) -> None:
        """Disconnect the vacuum if required."""
        if (
            "disconnected" in self.mqtt_data.mqtt_vac_connect_state
            or "lost" in self.mqtt_data.mqtt_vac_connect_state
        ):
            self.mqtt_data.mqtt_vac_stat = "disconnected"
            self.connector_data.ignore_data = False
            if self.mqtt_data.img_payload:
                self.connector_data.data_in = True

    async def _hypfer_handle_errors(self, errors) -> None:
        """Handle Hypfer errors."""
        self.mqtt_data.mqtt_vac_err = errors

    async def _hypfer_handle_battery_level(self, battery_state) -> None:
        """Handle Hypfer battery level."""
        if battery_state:
            self.mqtt_data.mqtt_vac_battery_level = int(battery_state)

    async def _hypfer_handle_map_segments(self, msg) -> None:
        """Handle MQTT message for map segments."""
        self.mqtt_data.mqtt_segments = await async_decode_mqtt_payload(msg)
        self.connector_data.room_store.set_rooms(self.mqtt_data.mqtt_segments)

    async def _hypfer_handle_mop_attachment(self, mop_state) -> None:
        """Handle mop attachment state."""
        if mop_state is not None:
            self.mqtt_data.mop_attached = _str_to_bool(mop_state)
            # Update shared mop_mode based on both attachment and operation mode
            self.config.shared.mop_mode = (
                self.mqtt_data.mop_attached
                and "mop" in self.mqtt_data.operation_mode.lower()
            )

    async def _hypfer_handle_dustbin_attachment(self, dustbin_state) -> None:
        """Handle dustbin attachment state."""
        if dustbin_state is not None:
            self.mqtt_data.dustbin_attached = _str_to_bool(dustbin_state)

    async def _hypfer_handle_watertank_attachment(self, watertank_state) -> None:
        """Handle watertank attachment state."""
        if watertank_state is not None:
            self.mqtt_data.watertank_attached = _str_to_bool(watertank_state)
            # Update shared mop_mode - watertank implies mopping capability
            self.config.shared.mop_mode = (
                self.mqtt_data.watertank_attached
                and "mop" in self.mqtt_data.operation_mode.lower()
            )

    async def _hypfer_handle_operation_mode(self, mode) -> None:
        """Handle operation mode preset."""
        self.mqtt_data.operation_mode = str(mode)
        # Update shared mop_mode only if mop is attached AND mode contains "mop"
        self.config.shared.mop_mode = (
            self.mqtt_data.mop_attached and "mop" in str(mode).lower()
        )

    async def _hypfer_handle_water_usage(self, water_level) -> None:
        """Handle water usage preset."""
        self.mqtt_data.water_usage = str(water_level)

    async def _hypfer_handle_dock_status(self, status) -> None:
        """Handle dock status."""
        self.mqtt_data.dock_status = str(status)
        # Convert dock status to user-friendly text
        match str(status):
            case "emptying":
                dock_text = "Dustbin Emptying"
            case "cleaning":
                dock_text = "Cleaning Mop Pads"
            case "drying":
                dock_text = "Drying Mop Pads"
            case _:
                # idle, error, pause, and unknown values pass through as-is
                dock_text = str(status)
        self.config.shared.dock_state = dock_text
