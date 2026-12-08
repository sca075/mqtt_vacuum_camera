"""
Consolidated ValetudoConnector with grouped data.
Last Updated on version: 2025.10.0
"""

from collections.abc import Callable
import json
from typing import Any, Dict

from homeassistant.components import mqtt, persistent_notification
from homeassistant.core import EventOrigin, HomeAssistant, callback
from valetudo_map_parser.config.types import RoomStore

from ...common import redact_ip_filter
from ...const import LOGGER, CameraModes
from .hypfer_handlers import (
    HypferHandlersMixin,
)
from .models import (
    ConfigData,
    ConnectorData,
    ConnectorPayload,
    MQTTData,
    PkohelrsData,
    RRMData,
)
from .pkohelrs_handlers import (
    PkohelrsHandlersMixin,
)
from .rand256_handlers import (
    Rand256HandlersMixin,
)
from .routing import (
    TopicRoute,
    async_decode_mqtt_payload,
)

_QOS = 0


class ValetudoConnector(
    HypferHandlersMixin, Rand256HandlersMixin, PkohelrsHandlersMixin
):
    """
    Valetudo Camera MQTT Connector.

    The topic handlers live in the Hypfer, Rand256 and Pkohelrs mixins. The
    routes in use are selected once, from the vacuum type, at init.
    """

    def __init__(
        self,
        mqtt_topic: str,
        hass: HomeAssistant,
        camera_shared: Any,
        is_rand256: bool = False,
    ):
        vacuum_identifier = mqtt_topic.split("/")[-1]
        command_topic = f"{mqtt_topic}/hass/{vacuum_identifier}_vacuum/command"
        mqtt_hass_vacuum = (
            f"homeassistant/vacuum/{vacuum_identifier}"
            f"/{vacuum_identifier}_vacuum/config"
        )

        self.config = ConfigData(
            mqtt_topic=mqtt_topic,
            command_topic=command_topic,
            mqtt_hass_vacuum=mqtt_hass_vacuum,
            shared=camera_shared,
            is_rrm=is_rand256,
        )
        self.connector_data = ConnectorData(
            hass=hass,
            file_name=camera_shared.file_name,
            room_store=RoomStore(camera_shared.file_name),
            data_in=False,
            ignore_data=False,
        )
        self.connector_payload = ConnectorPayload()
        self.is_rand256 = is_rand256
        self.mqtt_data = MQTTData()
        self.rrm_data = RRMData(rrm_command=f"{mqtt_topic}/command")
        self.pkohelrs_data = PkohelrsData()
        self._notification_listeners: Dict[str, Callable[[], None]] = {}
        self._routes: Dict[str, TopicRoute] = self._build_routes()

    def _build_routes(self) -> Dict[str, TopicRoute]:
        """Build the topic routes for the vacuum type chosen at init."""
        routes = self._common_routes()
        if self.is_rand256:
            routes += self._rand256_routes()
        else:
            routes += self._hypfer_routes() + self._pkohelrs_routes()
        routes_by_topic = {route.topic: route for route in routes}
        if len(routes_by_topic) != len(routes):
            raise ValueError(f"{self.connector_data.file_name}: duplicate MQTT topics")
        return routes_by_topic

    def _common_routes(self) -> list[TopicRoute]:
        """Return the topic routes shared by every vacuum type."""
        return [
            TopicRoute(
                self.config.command_topic,
                self.async_handle_start_command,
                raw_payload=True,
            ),
            TopicRoute(
                self.config.mqtt_hass_vacuum,
                self._handle_hass_vacuum_config,
                decode=True,
            ),
            TopicRoute(
                f"{self.config.mqtt_topic}/WifiConfigurationCapability/ips",
                self._handle_vacuum_ips,
                decode=True,
            ),
        ]

    async def update_data(self, process: bool = True):
        """
        Update the data from MQTT.
        Unzips the data and returns the JSON based on the data type.
        """
        if not self.mqtt_data.img_payload:
            return None, None

        payload = self.mqtt_data.img_payload[0]
        data_type = self.mqtt_data.img_payload[1]
        if payload and process:
            # Await the result once the worker processes the task
            result = payload
            self.config.is_rrm = self.is_rand256
            self.connector_data.data_in = True
            return result, data_type

        self.connector_data.ignore_data = True
        self.connector_data.data_in = False
        self.config.is_rrm = False
        return None, data_type

    async def get_vacuum_status(self) -> str | None:
        """Return the vacuum status."""
        if (self.mqtt_data.mqtt_vac_stat == "error") or (
            self.rrm_data.mqtt_vac_re_stat == "error"
        ):
            self.connector_data.hass.bus.async_fire(
                "valetudo_error",
                {
                    "entity_id": f"vacuum.{self.connector_data.file_name}",
                    "error": self.mqtt_data.mqtt_vac_err,
                },
                EventOrigin.local,
            )
            return "error"
        if self.is_rand256 and self.rrm_data.mqtt_vac_re_stat:
            return str(self.rrm_data.mqtt_vac_re_stat).lower()
        return str(self.mqtt_data.mqtt_vac_stat).lower()

    async def get_vacuum_error(self) -> str:
        """Return the vacuum error."""
        return str(self.mqtt_data.mqtt_vac_err)

    async def get_battery_level(self) -> str:
        """Return vacuum battery level."""
        level = self.mqtt_data.mqtt_vac_battery_level
        # str(None) would return the literal string "None", which
        # valetudo_map_parser's vacuum_bat_charged() later feeds to int()
        # and crashes on. Fall back to 0 while no battery data is available
        # (e.g. the vacuum is offline) instead of propagating that string.
        return str(level) if level is not None else "0"

    async def get_vacuum_connection_state(self) -> bool:
        """Return the vacuum connection state."""
        self.config.shared.vacuum_connection = bool(
            self.mqtt_data.mqtt_vac_connect_state == "ready"
        )
        return self.config.shared.vacuum_connection

    def get_destinations(self) -> Any:
        """Return the destinations used only for Rand256."""
        return self.rrm_data.rrm_destinations

    async def get_rand256_active_segments(self) -> list:
        """Return the active segments used only for Rand256."""
        return list(self.rrm_data.rrm_active_segments)

    def is_data_available(self) -> bool:
        """Check and return the data availability."""
        return bool(self.connector_data.data_in)

    async def get_rand256_attributes(self):
        """Return the vacuum attributes if available."""
        return self.rrm_data.rrm_attributes if self.rrm_data.rrm_attributes else {}

    async def get_mop_attachment_status(self) -> bool:
        """Return mop attachment status."""
        return self.mqtt_data.mop_attached

    async def get_dustbin_attachment_status(self) -> bool:
        """Return dustbin attachment status."""
        return self.mqtt_data.dustbin_attached

    async def get_watertank_attachment_status(self) -> bool:
        """Return watertank attachment status."""
        return self.mqtt_data.watertank_attached

    async def get_operation_mode(self) -> str:
        """Return operation mode preset."""
        return self.mqtt_data.operation_mode

    async def get_water_usage(self) -> str:
        """Return water usage preset."""
        return self.mqtt_data.water_usage

    async def get_dock_status(self) -> str:
        """Return dock status."""
        return self.mqtt_data.dock_status

    async def get_valetudo_events(self) -> dict:
        """Return Valetudo events dictionary."""
        return self.mqtt_data.valetudo_events

    async def _hypfer_handle_valetudo_events(self, events) -> None:
        """Handle Valetudo events (errors, warnings, etc.).

        Valetudo retains the events topic in MQTT. Each event has a 'processed'
        flag that Valetudo sets to True once the event has been acknowledged via
        any interface (its own web UI, the HTTP API, or the MQTT interact topic).
        'processed' does NOT mean a specific interface was used — it just means
        someone acknowledged it somewhere.

        Bidirectional sync:
        - Valetudo → HA: when an unprocessed event arrives, a persistent
          notification is created in HA and a state-change listener is registered
          so that dismissing the notification propagates back to Valetudo.
        - HA → Valetudo: when the user dismisses the HA notification,
          _dismiss_valetudo_event publishes to the MQTT interact topic, causing
          Valetudo to mark the event as processed and republish the events topic.
        - Valetudo → HA (reverse): when an event is dismissed on the vacuum
          (e.g. in the Valetudo web UI), Valetudo republishes the topic without
          it (it only publishes unprocessed events), so tracked notifications
          missing from the payload are dismissed automatically. An event with
          processed=True is handled the same way.
        """
        if events is None or not isinstance(events, dict):
            return
        self.mqtt_data.valetudo_events = events
        active_notification_ids = set()
        for event_id, event_data in events.items():
            if not isinstance(event_data, dict):
                continue
            event_class = event_data.get("__class", "")
            processed = event_data.get("processed", True)

            if event_class == "ErrorStateValetudoEvent":
                notification_id = f"valetudo_error_{event_id}"
                if processed:
                    self._dismiss_ha_notification(notification_id)
                else:
                    active_notification_ids.add(notification_id)
                    error_message = event_data.get("message", "Unknown error")
                    self.mqtt_data.mqtt_vac_err = error_message
                    persistent_notification.async_create(
                        self.connector_data.hass,
                        message=f"**{self.connector_data.file_name}**\n\n{error_message}",
                        title="Valetudo Error",
                        notification_id=notification_id,
                    )
                    # Watch for the HA notification being dismissed so we can
                    # propagate the dismissal back to Valetudo.
                    self._register_notification_dismiss_listener(
                        event_id, "ok", notification_id
                    )

        # Valetudo only publishes unprocessed events, so an event dismissed on
        # the vacuum simply disappears from the payload. Any notification we
        # are still tracking that is no longer active has been dismissed there.
        # Notifications dismissed in HA are already untracked, so they are not
        # affected.
        for notification_id in list(self._notification_listeners):
            if notification_id not in active_notification_ids:
                self._dismiss_ha_notification(notification_id)

    def _dismiss_ha_notification(self, notification_id: str) -> None:
        """Dismiss an HA notification because Valetudo no longer reports it as active.

        Unsubscribe BEFORE dismissing so our own dismiss call doesn't echo back
        through the REMOVED callback and re-publish the interact command
        Valetudo already processed.
        """
        self._unsubscribe_notification_listener(notification_id)
        persistent_notification.async_dismiss(
            self.connector_data.hass,
            notification_id=notification_id,
        )

    def _unsubscribe_notification_listener(self, notification_id: str) -> None:
        """Remove and invoke a tracked persistent-notification callback, if any."""
        unsubscribe = self._notification_listeners.pop(notification_id, None)
        if unsubscribe is None:
            return
        unsubscribe()
        if unsubscribe in self.connector_data.unsubscribe_handlers:
            self.connector_data.unsubscribe_handlers.remove(unsubscribe)

    def _register_notification_dismiss_listener(
        self, event_id: str, interaction: str, notification_id: str
    ) -> None:
        """Register a dispatcher callback for persistent-notification removal.

        Persistent notifications stopped creating state machine entities in
        Home Assistant 2023.6, so tracking ``persistent_notification.<id>`` via
        ``async_track_state_change_event`` never fires. We use
        ``persistent_notification.async_register_callback`` and match on
        ``UpdateType.REMOVED`` + our ``notification_id`` instead.

        When the user dismisses the HA notification the callback schedules
        ``_dismiss_valetudo_event`` to publish the interact command, completing
        the HA → Valetudo direction of the bidirectional sync.

        Guards against duplicate registration: if a listener is already tracked
        for this notification_id, the call is a no-op.
        """
        if notification_id in self._notification_listeners:
            return

        @callback
        def _on_notification_update(
            update_type: persistent_notification.UpdateType,
            notifications: Dict[str, Any],
        ) -> None:
            if (
                update_type == persistent_notification.UpdateType.REMOVED
                and notification_id in notifications
            ):
                # Notification dismissed in HA — propagate back to Valetudo.
                self._unsubscribe_notification_listener(notification_id)
                self.connector_data.hass.async_create_task(
                    self._dismiss_valetudo_event(event_id, interaction)
                )

        unsub = persistent_notification.async_register_callback(
            self.connector_data.hass, _on_notification_update
        )
        self._notification_listeners[notification_id] = unsub
        self.connector_data.unsubscribe_handlers.append(unsub)

    async def _dismiss_valetudo_event(self, event_id: str, interaction: str) -> None:
        """Publish an interact command to Valetudo via MQTT to mark an event as processed.

        Valetudo's MQTT interact topic expects:
            {"id": "<event_id>", "interaction": "<interaction>"}

        The interaction value is event-class-specific:
            - ErrorStateValetudoEvent       → "ok"
            - ConsumableDepletedValetudoEvent → "reset"

        Source: ValetudoEventsNodeMqttHandle.js in the Valetudo backend.
        """
        topic = f"{self.config.mqtt_topic}/ValetudoEvents/valetudo_events/interact/set"
        await self.publish_to_broker(
            topic, {"id": event_id, "interaction": interaction}
        )
        LOGGER.debug(
            "%s: Sent dismiss for Valetudo event %s (interaction=%s)",
            self.connector_data.file_name,
            event_id,
            interaction,
        )

    async def async_fire_event_restart_camera(
        self, event_text: str = "event_vacuum_start", data: str = ""
    ) -> None:
        """Fire event to restart the camera."""
        self.connector_data.hass.bus.async_fire(
            event_text,
            {
                "device_id": f"mqtt_vacuum_{self.connector_data.file_name}",
                "type": "mqtt_payload",
                "data": data,
            },
            EventOrigin.local,
        )

    async def async_handle_start_command(self, msg) -> None:
        """Handle start command."""
        if str(msg.payload).lower() == "start":
            await self.async_fire_event_restart_camera(data=str(msg.payload))

    async def publish_to_broker(
        self, cust_topic: str, cust_payload: dict, retain: bool = False
    ) -> None:
        """Publish data to MQTT using the internal mqtt_topic prefix for custom topics."""
        payload = json.dumps(cust_payload)
        await mqtt.async_publish(
            hass=self.connector_data.hass,
            topic=cust_topic,
            payload=payload,
            qos=_QOS,
            retain=retain,
        )

    async def async_subscribe_to_topics(self) -> None:
        """Subscribe to the MQTT topics of the vacuum type (Hypfer or Rand256)."""
        if self.config.mqtt_topic:
            LOGGER.debug(
                "%s: Subscribing %d topics (rand256=%s)",
                self.connector_data.file_name,
                len(self._routes),
                self.is_rand256,
            )
            for route in self._routes.values():
                options = {"encoding": None} if route.raw_payload else {}
                self.connector_data.unsubscribe_handlers.append(
                    await mqtt.async_subscribe(
                        self.connector_data.hass,
                        route.topic,
                        self.async_message_received,
                        _QOS,
                        **options,
                    )
                )

    async def async_unsubscribe_from_topics(self) -> None:
        """Unsubscribe from all MQTT topics."""
        LOGGER.debug("%s: Unsubscribing topics!!!", self.connector_data.file_name)
        for unsubscribe in self.connector_data.unsubscribe_handlers:
            unsubscribe()

    @redact_ip_filter
    def _log_vacuum_ips(self, ips: str) -> str:
        """Log vacuum IPs with redaction"""
        if ips:
            self.config.shared.vacuum_ips = ips
        return f"{self.connector_data.file_name}: Vacuum IPs: {ips}"

    @callback
    async def async_message_received(self, msg) -> None:
        """Route an incoming MQTT message to the handler of its topic."""
        self.connector_data.rcv_topic = msg.topic
        if self.config.shared.camera_mode != CameraModes.MAP_VIEW:
            return
        route = self._routes.get(msg.topic)
        if route is None:
            return
        payload = await async_decode_mqtt_payload(msg) if route.decode else msg
        await route.handler(payload)

    async def _handle_hass_vacuum_config(self, temp_json) -> None:
        """Handle the Home Assistant vacuum discovery config to get the vacuum API URL."""
        if isinstance(temp_json, dict):
            self.config.shared.vacuum_api = temp_json.get("device", {}).get(
                "configuration_url", None
            )
        elif isinstance(temp_json, str):
            self.config.shared.vacuum_api = temp_json
        else:
            self.config.shared.vacuum_api = None
        LOGGER.debug(
            "%s: Vacuum API URL: %s",
            self.connector_data.file_name,
            self.config.shared.vacuum_api,
        )

    async def _handle_vacuum_ips(self, vacuum_host_ip) -> None:
        """Handle the vacuum IPs, keeping the first one if a list is sent."""
        self.config.shared.vacuum_ips = (
            vacuum_host_ip.split(",")[0]
            if len(vacuum_host_ip.split(",")) > 1
            else vacuum_host_ip
        )
        LOGGER.debug(self._log_vacuum_ips(self.config.shared.vacuum_ips))
