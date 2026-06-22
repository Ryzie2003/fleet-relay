from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RobotRead(ORMModel):
    id: str
    zone: str
    capabilities: list[str]
    position: dict[str, float]
    battery: float
    connection_state: str
    operating_state: str
    active_mission_id: str | None
    last_seen_at: datetime


class DeliveryCreate(BaseModel):
    package_id: str = "package_1"
    source_waypoint: str = "storage_shelf_1"
    destination_waypoint: str = "secure_room_1"


class FailureRequest(BaseModel):
    failure_type: str = Field(pattern="^(disconnect|action_failure|low_battery)$")


class VDAHeader(BaseModel):
    headerId: int
    timestamp: datetime
    version: str = "2.2.0"
    manufacturer: str
    serialNumber: str


class VDAAction(BaseModel):
    actionId: str
    actionType: str
    blockingType: str = "HARD"
    actionParameters: list[dict[str, str]] = []


class VDANode(BaseModel):
    nodeId: str
    sequenceId: int
    released: bool = True
    nodePosition: dict[str, Any]
    actions: list[VDAAction] = []


class VDAEdge(BaseModel):
    edgeId: str
    sequenceId: int
    startNodeId: str
    endNodeId: str
    released: bool = True
    actions: list[VDAAction] = []


class VDAOrder(VDAHeader):
    orderId: str
    orderUpdateId: int = 0
    nodes: list[VDANode]
    edges: list[VDAEdge]

