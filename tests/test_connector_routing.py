"""Tests for the ValetudoConnector topic routing and per-vacuum-type subscriptions."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.mqtt_vacuum_camera.const import CameraModes
from custom_components.mqtt_vacuum_camera.utils.connection.connector import (
    ValetudoConnector,
)

BASE = "valetudo/TestRobot"
CONNECTOR_MODULE = "custom_components.mqtt_vacuum_camera.utils.connection.connector"


def _make_connector(is_rand256: bool = False) -> ValetudoConnector:
    """Build a ValetudoConnector with minimal mocks."""
    hass = MagicMock()
    shared = MagicMock()
    shared.file_name = "test_vacuum"
    shared.camera_mode = CameraModes.MAP_VIEW

    with patch(f"{CONNECTOR_MODULE}.RoomStore"):
        return ValetudoConnector(
            mqtt_topic=BASE,
            hass=hass,
            camera_shared=shared,
            is_rand256=is_rand256,
        )


def _msg(topic: str, payload) -> SimpleNamespace:
    return SimpleNamespace(topic=topic, payload=payload)


def test_hypfer_routes_exclude_rand256_topics():
    connector = _make_connector(is_rand256=False)

    assert f"{BASE}/MapData/map-data" in connector._routes
    assert f"{BASE}/maploader/status" in connector._routes
    assert f"{BASE}/map_data" not in connector._routes
    assert f"{BASE}/destinations" not in connector._routes
    assert connector.rrm_data.rrm_command not in connector._routes


def test_rand256_routes_exclude_hypfer_topics():
    connector = _make_connector(is_rand256=True)

    assert f"{BASE}/map_data" in connector._routes
    assert connector.rrm_data.rrm_command in connector._routes
    assert f"{BASE}/MapData/map-data" not in connector._routes
    assert f"{BASE}/maploader/status" not in connector._routes
    assert f"{BASE}/BatteryStateAttribute/level" not in connector._routes


@pytest.mark.parametrize("is_rand256", [False, True])
def test_common_routes_always_present(is_rand256):
    connector = _make_connector(is_rand256=is_rand256)

    assert connector.config.command_topic in connector._routes
    assert connector.config.mqtt_hass_vacuum in connector._routes
    assert f"{BASE}/WifiConfigurationCapability/ips" in connector._routes


@pytest.mark.asyncio
async def test_subscribe_uses_raw_encoding_only_for_binary_topics():
    connector = _make_connector(is_rand256=False)

    with patch(f"{CONNECTOR_MODULE}.mqtt.async_subscribe", new=AsyncMock()) as sub:
        await connector.async_subscribe_to_topics()

    subscribed = {call.args[1]: call.kwargs for call in sub.call_args_list}
    assert set(subscribed) == set(connector._routes)
    assert subscribed[f"{BASE}/MapData/map-data"] == {"encoding": None}
    assert subscribed[connector.config.command_topic] == {"encoding": None}
    assert subscribed[f"{BASE}/BatteryStateAttribute/level"] == {}
    assert len(connector.connector_data.unsubscribe_handlers) == len(subscribed)


@pytest.mark.asyncio
async def test_decoded_payload_reaches_hypfer_handler():
    connector = _make_connector()

    await connector.async_message_received(
        _msg(f"{BASE}/BatteryStateAttribute/level", "55")
    )

    assert connector.mqtt_data.mqtt_vac_battery_level == 55


@pytest.mark.asyncio
async def test_hypfer_map_data_dropped_while_ignore_data():
    connector = _make_connector()
    connector.connector_data.ignore_data = True

    await connector.async_message_received(_msg(f"{BASE}/MapData/map-data", b"map"))

    assert connector.mqtt_data.img_payload is None


@pytest.mark.asyncio
async def test_hypfer_map_data_stores_raw_message():
    connector = _make_connector()
    msg = _msg(f"{BASE}/MapData/map-data", b"map")

    await connector.async_message_received(msg)

    assert connector.mqtt_data.img_payload == [msg, "Hypfer"]
    assert connector.connector_data.data_in is True


@pytest.mark.asyncio
async def test_rand256_attributes_set_error_description():
    connector = _make_connector(is_rand256=True)
    payload = '{"last_run_stats": {"errorDescription": "Stuck"}}'

    await connector.async_message_received(_msg(f"{BASE}/attributes", payload))

    assert connector.mqtt_data.mqtt_vac_err == "Stuck"


@pytest.mark.asyncio
async def test_rand256_start_command_fires_restart_event():
    connector = _make_connector(is_rand256=True)
    connector.async_fire_event_restart_camera = AsyncMock()

    await connector.async_message_received(
        _msg(connector.rrm_data.rrm_command, "start")
    )

    connector.async_fire_event_restart_camera.assert_awaited_once_with(data="start")


@pytest.mark.asyncio
async def test_topic_of_other_vacuum_type_is_ignored():
    connector = _make_connector(is_rand256=False)

    await connector.async_message_received(_msg(f"{BASE}/destinations", '{"rooms": []}'))

    assert connector.rrm_data.rrm_destinations is None


@pytest.mark.asyncio
async def test_messages_ignored_outside_map_view():
    connector = _make_connector()
    connector.config.shared.camera_mode = CameraModes.CAMERA_STANDBY

    await connector.async_message_received(
        _msg(f"{BASE}/BatteryStateAttribute/level", "55")
    )

    assert connector.mqtt_data.mqtt_vac_battery_level is None
