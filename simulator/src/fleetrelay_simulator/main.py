from __future__ import annotations

import argparse
import json
import math
import os
import signal
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
import yaml


class RobotSimulator:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.serial = config["serial_number"]
        self.manufacturer = config.get("manufacturer", "fleetrelay")
        self.position = dict(config["initial_position"])
        self.battery = float(config.get("battery", 100))
        self.speed = float(config.get("speed", 45))
        self.connected = False
        self.running = True
        self.current_order: dict[str, Any] | None = None
        self.order_state = "IDLE"
        self.action_states: list[dict[str, Any]] = []
        self.header_id = 0
        self.fail_next_action = False
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.serial)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.will_set(self.topic("connection"), self.connection_payload("OFFLINE"), qos=1, retain=True)

    def topic(self, suffix: str) -> str:
        return f"fleetrelay/v2/{self.manufacturer}/{self.serial}/{suffix}"

    def connection_payload(self, state: str) -> str:
        return json.dumps(
            {
                **self.header(),
                "connectionState": state,
            }
        )

    def header(self) -> dict[str, Any]:
        self.header_id += 1
        return {
            "headerId": self.header_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": "2.2.0",
            "manufacturer": self.manufacturer,
            "serialNumber": self.serial,
        }

    def on_connect(self, client: mqtt.Client, _userdata: Any, _flags: Any, reason: Any, _props: Any) -> None:
        self.connected = reason == 0
        client.subscribe(self.topic("order"), qos=1)
        client.subscribe(self.topic("instantActions"), qos=1)
        client.publish(self.topic("connection"), self.connection_payload("ONLINE"), qos=1, retain=True)
        client.publish(
            self.topic("factsheet"),
            json.dumps(
                {
                    **self.header(),
                    "typeSpecification": {"seriesName": "FleetRelay CPU Simulator"},
                    "protocolFeatures": {"optionalParameters": self.config["capabilities"]},
                }
            ),
            qos=1,
            retain=True,
        )

    def on_message(self, _client: mqtt.Client, _userdata: Any, message: mqtt.MQTTMessage) -> None:
        payload = json.loads(message.payload)
        if message.topic.endswith("/order"):
            if self.current_order and self.current_order.get("orderId") == payload.get("orderId"):
                return
            self.current_order = payload
            threading.Thread(target=self.execute_order, args=(payload,), daemon=True).start()
        else:
            action = payload.get("action")
            if action == "disconnect":
                self.client.publish(
                    self.topic("connection"), self.connection_payload("OFFLINE"), qos=1, retain=True
                )
                self.connected = False
            elif action == "reconnect" and not self.connected:
                self.connected = True
                self.client.publish(
                    self.topic("connection"), self.connection_payload("ONLINE"), qos=1, retain=True
                )
            elif action == "action_failure":
                self.fail_next_action = True
            elif action == "low_battery":
                self.battery = 5

    def connect(self) -> None:
        host = os.getenv("MQTT_HOST", "localhost")
        port = int(os.getenv("MQTT_PORT", "1883"))
        self.client.connect(host, port, 30)
        threading.Thread(target=self.client.loop_forever, daemon=True).start()

    def execute_action(self, action: dict[str, Any]) -> bool:
        state = {
            "actionId": action["actionId"],
            "actionType": action["actionType"],
            "actionStatus": "RUNNING",
        }
        self.action_states = [state]
        self.publish_state()
        time.sleep(0.7)
        if self.fail_next_action:
            self.fail_next_action = False
            state["actionStatus"] = "FAILED"
            state["resultDescription"] = "injected failure"
            self.publish_state()
            return False
        state["actionStatus"] = "FINISHED"
        parameters = {p["key"]: p["value"] for p in action.get("actionParameters", [])}
        state["resultDescription"] = parameters.get("station", action["actionType"])
        self.publish_state()
        return True

    def execute_order(self, order: dict[str, Any]) -> None:
        self.order_state = "RUNNING"
        self.action_states = []
        self.publish_state()
        for node in order["nodes"]:
            for action in node.get("actions", []):
                if not self.execute_action(action):
                    self.order_state = "FAILED"
                    self.publish_state()
                    return
            target = node["nodePosition"]
            while self.running and self.connected:
                dx = target["x"] - self.position["x"]
                dy = target["y"] - self.position["y"]
                remaining = math.hypot(dx, dy)
                if remaining < 2:
                    self.position = {"x": target["x"], "y": target["y"]}
                    break
                step = min(self.speed * 0.2, remaining)
                self.position["x"] += dx / remaining * step
                self.position["y"] += dy / remaining * step
                self.battery = max(0, self.battery - 0.03)
                self.publish_state()
                time.sleep(0.2)
        if self.connected:
            self.order_state = "FINISHED"
            self.action_states = []
            self.publish_state()

    def publish_state(self) -> None:
        if not self.connected:
            return
        payload = {
            **self.header(),
            "orderId": self.current_order.get("orderId", "") if self.current_order else "",
            "orderUpdateId": 0,
            "orderState": self.order_state,
            "agvPosition": {
                "x": round(self.position["x"], 2),
                "y": round(self.position["y"], 2),
                "theta": 0,
                "mapId": "fleetrelay-demo",
                "positionInitialized": True,
            },
            "velocity": {"vx": self.speed if self.order_state == "RUNNING" else 0, "vy": 0},
            "batteryState": {"batteryCharge": round(self.battery, 2), "charging": False},
            "operatingMode": "AUTOMATIC",
            "nodeStates": [],
            "edgeStates": [],
            "actionStates": self.action_states,
            "errors": [],
        }
        self.client.publish(self.topic("state"), json.dumps(payload), qos=1)

    def run(self) -> None:
        self.connect()
        while self.running:
            self.publish_state()
            time.sleep(1)


def load_config(path: str) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    robot = RobotSimulator(load_config(args.config))
    signal.signal(signal.SIGTERM, lambda *_: setattr(robot, "running", False))
    robot.run()


if __name__ == "__main__":
    main()
