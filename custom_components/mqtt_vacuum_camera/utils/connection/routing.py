"""
MQTT topic routing helpers for the ValetudoConnector.
Last Updated on version: 2025.10.0
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import json
from typing import Any

from ...const import LOGGER


@dataclass(frozen=True)
class TopicRoute:
    """
    Link a full MQTT topic to its handler.

    raw_payload: subscribe with encoding=None (binary payload, e.g. map data).
    decode: call the handler with the decoded payload instead of the message.
    """

    topic: str
    handler: Callable[[Any], Awaitable[None]]
    raw_payload: bool = False
    decode: bool = False


async def async_decode_mqtt_payload(msg) -> Any:
    """Decode the Vacuum payload."""

    def parse_string_payload(string_payload: str) -> Any:
        if string_payload.startswith("{") and string_payload.endswith("}"):
            try:
                return json.loads(string_payload)
            except json.JSONDecodeError:
                return string_payload
        if string_payload.isdigit() or string_payload.replace(".", "", 1).isdigit():
            try:
                return (
                    float(string_payload)
                    if "." in string_payload
                    else int(string_payload)
                )
            except ValueError:
                pass
        return string_payload

    try:
        if isinstance(msg.payload, str):
            return parse_string_payload(msg.payload)
        if isinstance(msg.payload, (int, float, bytes)):
            return msg.payload
        return msg.payload
    except (ValueError, TypeError) as e:
        LOGGER.warning("Error during payload decoding: %r", e)
