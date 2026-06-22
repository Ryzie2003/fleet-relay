from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Callable

import paho.mqtt.client as mqtt

from fleetrelay.config import settings
from fleetrelay.domain.facility import WAYPOINTS

log = logging.getLogger(__name__)


class MQTTGateway:
    def __init__(self, on_message: Callable[[str, dict[str, Any]], None]):
        self.on_message_handler = on_message
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fleetrelay-orchestrator")
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.connected = False

    def start(self) -> None:
        def connect() -> None:
            try:
                self.client.connect(settings.mqtt_host, settings.mqtt_port, 30)
                self.client.loop_forever()
            except OSError:
                log.warning("MQTT unavailable; standalone API remains available")

        threading.Thread(target=connect, daemon=True).start()

    def stop(self) -> None:
        self.client.disconnect()

    def _on_connect(self, client: mqtt.Client, _userdata: Any, _flags: Any, reason: Any, _props: Any) -> None:
        self.connected = reason == 0
        client.subscribe("fleetrelay/v2/+/+/state")
        client.subscribe("fleetrelay/v2/+/+/connection")

    def _on_message(self, _client: mqtt.Client, _userdata: Any, message: mqtt.MQTTMessage) -> None:
        try:
            self.on_message_handler(message.topic, json.loads(message.payload))
        except (ValueError, UnicodeDecodeError):
            log.exception("Invalid MQTT payload on %s", message.topic)

    def publish_order(self, serial: str, mission_id: str, tasks: list[dict[str, Any]]) -> None:
        route = next(task for task in tasks if task["type"] == "route")
        nodes = []
        edges = []
        sequence = 0
        action_tasks = [task for task in tasks if task["type"] == "action"]
        for index, waypoint in enumerate(route["waypoints"]):
            actions = []
            if index == 0 and action_tasks:
                actions.append(self._action(action_tasks[0], mission_id, 0))
            if index == len(route["waypoints"]) - 1 and len(action_tasks) > 1:
                actions.append(self._action(action_tasks[-1], mission_id, 1))
            nodes.append(
                {
                    "nodeId": waypoint,
                    "sequenceId": sequence,
                    "released": True,
                    "nodePosition": {**WAYPOINTS[waypoint], "mapId": "fleetrelay-demo"},
                    "actions": actions,
                }
            )
            if index:
                edges.append(
                    {
                        "edgeId": f"{route['waypoints'][index-1]}-{waypoint}",
                        "sequenceId": sequence - 1,
                        "startNodeId": route["waypoints"][index - 1],
                        "endNodeId": waypoint,
                        "released": True,
                        "actions": [],
                    }
                )
            sequence += 2
        payload = {
            "headerId": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": "2.2.0",
            "manufacturer": settings.mqtt_manufacturer,
            "serialNumber": serial,
            "orderId": mission_id,
            "orderUpdateId": 0,
            "nodes": nodes,
            "edges": edges,
        }
        topic = f"fleetrelay/v2/{settings.mqtt_manufacturer}/{serial}/order"
        self.client.publish(topic, json.dumps(payload), qos=1)

    @staticmethod
    def _action(task: dict[str, Any], mission_id: str, index: int) -> dict[str, Any]:
        parameters = [
            {"key": key, "value": str(value)}
            for key, value in task.items()
            if key not in {"type", "action"}
        ]
        return {
            "actionId": f"{mission_id}-action-{index}",
            "actionType": task["action"],
            "blockingType": "HARD",
            "actionParameters": parameters,
        }

