from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, cast

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, inspect as sqlalchemy_inspect, select
from sqlalchemy.orm import Session

from fleetrelay.config import settings
from fleetrelay.domain.facility import ROBOT_SEEDS, WAYPOINTS
from fleetrelay.domain.models import (
    Base,
    CustodyEvent,
    Delivery,
    DeliverySegment,
    Handoff,
    Mission,
    Package,
    Robot,
    SystemEvent,
    now,
)
from fleetrelay.domain.schemas import DeliveryCreate, FailureRequest, RobotRead
from fleetrelay.domain.services import (
    assign_robot,
    create_mission,
    decompose_delivery,
    emit,
    make_handoff,
    transition_handoff,
)
from fleetrelay.infrastructure.database import SessionLocal, engine, get_db
from fleetrelay.integrations.nvidia import MissionControlAdapter, MissionDispatchAdapter
from fleetrelay.mqtt.client import MQTTGateway

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger(__name__)


class EventHub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def broadcast(self, event: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for client in self.clients:
            try:
                await client.send_json(event)
            except RuntimeError:
                dead.append(client)
        self.clients.difference_update(dead)

    def from_thread(self, event: dict[str, Any]) -> None:
        if self.loop:
            asyncio.run_coroutine_threadsafe(self.broadcast(event), self.loop)


hub = EventHub()


def serialize(model: Any) -> dict[str, Any]:
    return {
        attribute.key: getattr(model, attribute.key)
        for attribute in sqlalchemy_inspect(model).mapper.column_attrs
    }


def seed(db: Session) -> None:
    for item in ROBOT_SEEDS:
        robot = db.get(Robot, item["id"])
        if not robot:
            db.add(Robot(**item))
    if not db.get(Package, "package_1"):
        db.add(
            Package(
                id="package_1",
                label="Demo Package",
                current_waypoint="storage_shelf_1",
                status="WAITING",
            )
        )
    db.commit()


def launch_segment(db: Session, segment: DeliverySegment) -> Mission | None:
    robot = db.get(Robot, segment.assigned_robot_id) if segment.assigned_robot_id else None
    if robot is None:
        robot = assign_robot(db, segment)
    if robot is None:
        emit(db, "NO_ELIGIBLE_ROBOT", "segment", segment.id, zone=segment.required_zone)
        db.commit()
        return None
    mission = create_mission(db, segment, robot)
    mission.status = "RUNNING"
    segment.status = "RUNNING"
    db.commit()
    if settings.integration_mode == "mission_dispatch":
        result = asyncio.run(
            MissionDispatchAdapter(settings.mission_dispatch_url).submit(
                robot.id, mission.mission_tree
            )
        )
        mission.external_mission_id = str(result.get("id") or result.get("mission_id") or "")
        db.commit()
    elif settings.integration_mode == "mission_control":
        result = asyncio.run(
            MissionControlAdapter(settings.mission_control_url).submit(
                {"robot_name": robot.id, "mission_tree": mission.mission_tree}
            )
        )
        mission.external_mission_id = str(result.get("id") or result.get("mission_id") or "")
        db.commit()
    else:
        gateway.publish_order(robot.serial_number, mission.id, mission.mission_tree)
    return mission


def process_action(db: Session, mission: Mission, action: dict[str, Any]) -> None:
    if action.get("actionStatus") != "FINISHED":
        return
    segment = db.get(DeliverySegment, mission.segment_id)
    if segment is None:
        return
    delivery = db.get(Delivery, segment.delivery_id)
    package = db.get(Package, delivery.package_id) if delivery else None
    action_type = action.get("actionType")
    if not delivery or not package:
        return
    if action_type == "pickup":
        idempotency_key = f"{mission.id}:pickup"
        if db.scalar(
            select(CustodyEvent).where(CustodyEvent.idempotency_key == idempotency_key)
        ):
            return
        package.current_custodian_robot_id = mission.robot_id
        package.status = "IN_TRANSIT"
        db.add(
            CustodyEvent(
                package_id=package.id,
                delivery_id=delivery.id,
                previous_custodian=None,
                new_custodian=mission.robot_id,
                event_type="PICKED_UP",
                idempotency_key=idempotency_key,
            )
        )
    elif action_type in {"offerHandoff", "acceptHandoff"}:
        station = action.get("resultDescription") or (
            "handoff_a" if segment.sequence_number in {1, 2} else "handoff_b"
        )
        handoff = db.scalar(
            select(Handoff).where(
                Handoff.delivery_id == delivery.id,
                Handoff.station_id == station,
                Handoff.state.not_in(["COMMITTED", "FAILED", "EXPIRED", "CANCELLED"]),
            )
        )
        if handoff:
            transition_handoff(db, handoff, "offer" if action_type == "offerHandoff" else "accept")
    elif action_type == "secureDelivery":
        idempotency_key = f"{mission.id}:delivered"
        if db.scalar(
            select(CustodyEvent).where(CustodyEvent.idempotency_key == idempotency_key)
        ):
            return
        package.current_waypoint = delivery.destination_waypoint
        package.current_custodian_robot_id = None
        package.status = "DELIVERED"
        db.add(
            CustodyEvent(
                package_id=package.id,
                delivery_id=delivery.id,
                previous_custodian=mission.robot_id,
                new_custodian=None,
                event_type="DELIVERED",
                idempotency_key=idempotency_key,
            )
        )


def on_mqtt_message(topic: str, payload: dict[str, Any]) -> None:
    serial = topic.split("/")[-2]
    try:
        with SessionLocal() as db:
            robot = db.scalar(select(Robot).where(Robot.serial_number == serial))
            if not robot:
                return
            if topic.endswith("/connection"):
                robot.connection_state = payload.get("connectionState", "OFFLINE")
                robot.last_seen_at = now()
                if robot.connection_state == "ONLINE" and not robot.active_mission_id:
                    robot.operating_state = "IDLE"
                emit(db, "ROBOT_CONNECTION", "robot", robot.id, state=robot.connection_state)
                if robot.connection_state == "OFFLINE":
                    recover_robot(db, robot)
            else:
                robot.connection_state = "ONLINE"
                robot.last_seen_at = now()
                if payload.get("agvPosition"):
                    robot.position = {
                        "x": payload["agvPosition"]["x"],
                        "y": payload["agvPosition"]["y"],
                    }
                robot.battery = payload.get("batteryState", {}).get(
                    "batteryCharge", robot.battery
                )
                for action in payload.get("actionStates", []):
                    if robot.active_mission_id:
                        mission = db.get(Mission, robot.active_mission_id)
                        if mission:
                            process_action(db, mission, action)
                if payload.get("orderState") in {"FINISHED", "FAILED"} and robot.active_mission_id:
                    finish_mission(db, robot, payload["orderState"])
            db.commit()
            robot_id = robot.id
        hub.from_thread({"type": "MQTT_UPDATE", "robot_id": robot_id})
    except Exception:
        log.exception("Failed to process MQTT message on %s", topic)


def finish_mission(db: Session, robot: Robot, result: str) -> None:
    mission = db.get(Mission, robot.active_mission_id)
    if not mission:
        return
    segment = db.get(DeliverySegment, mission.segment_id)
    if segment is None:
        robot.active_mission_id = None
        robot.operating_state = "ERROR"
        return
    mission.status = "COMPLETED" if result == "FINISHED" else "FAILED"
    segment.status = mission.status
    robot.active_mission_id = None
    robot.operating_state = "IDLE" if result == "FINISHED" else "ERROR"
    emit(db, "MISSION_FINISHED", "mission", mission.id, result=result)
    if result == "FINISHED":
        next_segment = db.scalar(
            select(DeliverySegment).where(
                DeliverySegment.delivery_id == segment.delivery_id,
                DeliverySegment.sequence_number == segment.sequence_number + 1,
            )
        )
        if next_segment:
            db.flush()
            launch_segment(db, next_segment)
        else:
            delivery = db.get(Delivery, segment.delivery_id)
            if delivery:
                delivery.status = "COMPLETED"
                delivery.completed_at = now()


def recover_robot(db: Session, robot: Robot) -> None:
    if not robot.active_mission_id:
        return
    mission = db.get(Mission, robot.active_mission_id)
    segment = db.get(DeliverySegment, mission.segment_id) if mission else None
    if not mission or not segment:
        return
    mission.status = "FAILED"
    segment.status = "PENDING"
    segment.assigned_robot_id = None
    segment.mission_id = None
    robot.active_mission_id = None
    robot.operating_state = "ERROR"
    delivery = db.get(Delivery, segment.delivery_id)
    if delivery:
        for handoff in db.scalars(
            select(Handoff).where(
                Handoff.delivery_id == delivery.id,
                Handoff.state.not_in(["COMMITTED", "FAILED", "EXPIRED", "CANCELLED"]),
            )
        ):
            if robot.id in {handoff.sender_robot_id, handoff.receiver_robot_id}:
                handoff.state = "FAILED"
                emit(db, "HANDOFF_FAILED", "handoff", handoff.id, robot_id=robot.id)
    emit(db, "RECOVERY_STARTED", "segment", segment.id, failed_robot=robot.id)
    db.flush()
    replacement = assign_robot(db, segment)
    if replacement and delivery:
        package = db.get(Package, delivery.package_id)
        next_segment = db.scalar(
            select(DeliverySegment).where(
                DeliverySegment.delivery_id == delivery.id,
                DeliverySegment.sequence_number == segment.sequence_number + 1,
            )
        )
        if package and segment.sequence_number > 1:
            recovery = make_handoff(
                db,
                delivery,
                package,
                segment.source_waypoint,
                robot.id,
                replacement.id,
            )
            recovery.state = "OFFERED"
            recovery.offered_at = now()
            db.flush()
            emit(
                db,
                "RECOVERY_HANDOFF_CREATED",
                "handoff",
                recovery.id,
                station=segment.source_waypoint,
                receiver=replacement.id,
            )
        if package and next_segment and next_segment.assigned_robot_id:
            make_handoff(
                db,
                delivery,
                package,
                segment.destination_waypoint,
                replacement.id,
                next_segment.assigned_robot_id,
            )
    launch_segment(db, segment)


gateway = MQTTGateway(on_mqtt_message)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    hub.loop = asyncio.get_running_loop()
    if settings.mqtt_enabled:
        gateway.start()
    yield
    if settings.mqtt_enabled:
        gateway.stop()


app = FastAPI(title="FleetRelay", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "healthy", "mqtt_connected": gateway.connected, "mode": settings.integration_mode}


@app.get("/api/facility")
def facility() -> dict[str, Any]:
    return {"waypoints": WAYPOINTS}


@app.get("/api/robots", response_model=list[RobotRead])
def robots(db: Session = Depends(get_db)) -> list[Robot]:
    return list(db.scalars(select(Robot).order_by(Robot.id)))


@app.get("/api/robots/{robot_id}", response_model=RobotRead)
def robot(robot_id: str, db: Session = Depends(get_db)) -> Robot:
    result = db.get(Robot, robot_id)
    if not result:
        raise HTTPException(404, "robot not found")
    return result


@app.post("/api/robots/{robot_id}/disconnect")
def disconnect(robot_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    robot = db.get(Robot, robot_id)
    if not robot:
        raise HTTPException(404, "robot not found")
    topic = f"fleetrelay/v2/fleetrelay/{robot.serial_number}/instantActions"
    gateway.client.publish(topic, '{"action":"disconnect"}', qos=1)
    return {"status": "disconnect requested"}


@app.post("/api/robots/{robot_id}/reconnect")
def reconnect(robot_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    robot = db.get(Robot, robot_id)
    if not robot:
        raise HTTPException(404, "robot not found")
    topic = f"fleetrelay/v2/fleetrelay/{robot.serial_number}/instantActions"
    gateway.client.publish(topic, '{"action":"reconnect"}', qos=1)
    return {"status": "reconnect requested"}


@app.post("/api/robots/{robot_id}/inject-failure")
def inject_failure(
    robot_id: str, request: FailureRequest, db: Session = Depends(get_db)
) -> dict[str, str]:
    robot = db.get(Robot, robot_id)
    if not robot:
        raise HTTPException(404, "robot not found")
    topic = f"fleetrelay/v2/fleetrelay/{robot.serial_number}/instantActions"
    gateway.client.publish(topic, f'{{"action":"{request.failure_type}"}}', qos=1)
    return {"status": "failure requested", "failure_type": request.failure_type}


@app.post("/api/deliveries")
def create_delivery(request: DeliveryCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    package = db.get(Package, request.package_id)
    if not package:
        package = Package(
            id=request.package_id,
            label=request.package_id,
            current_waypoint=request.source_waypoint,
            status="WAITING",
        )
        db.add(package)
    delivery = Delivery(
        package_id=request.package_id,
        source_waypoint=request.source_waypoint,
        destination_waypoint=request.destination_waypoint,
        status="RUNNING",
    )
    db.add(delivery)
    db.flush()
    segments = decompose_delivery(delivery.id)
    db.add_all(segments)
    db.flush()
    assigned: list[Robot] = []
    for segment in segments:
        robot = assign_robot(db, segment)
        if not robot:
            db.rollback()
            raise HTTPException(409, f"no eligible robot for {segment.required_zone}")
        assigned.append(robot)
    make_handoff(db, delivery, package, "handoff_a", assigned[0].id, assigned[1].id)
    make_handoff(db, delivery, package, "handoff_b", assigned[1].id, assigned[2].id)
    emit(db, "DELIVERY_CREATED", "delivery", delivery.id, package_id=package.id)
    db.commit()
    launch_segment(db, segments[0])
    return delivery_detail(delivery.id, db)


@app.get("/api/deliveries")
def deliveries(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [serialize(item) for item in db.scalars(select(Delivery).order_by(Delivery.created_at.desc()))]


def delivery_detail(delivery_id: str, db: Session) -> dict[str, Any]:
    delivery = db.get(Delivery, delivery_id)
    if not delivery:
        raise HTTPException(404, "delivery not found")
    segments = db.scalars(
        select(DeliverySegment)
        .where(DeliverySegment.delivery_id == delivery_id)
        .order_by(DeliverySegment.sequence_number)
    ).all()
    handoffs = db.scalars(select(Handoff).where(Handoff.delivery_id == delivery_id)).all()
    return {
        **serialize(delivery),
        "segments": [serialize(item) for item in segments],
        "handoffs": [serialize(item) for item in handoffs],
    }


@app.get("/api/deliveries/{delivery_id}")
def get_delivery(delivery_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    return delivery_detail(delivery_id, db)


@app.post("/api/deliveries/{delivery_id}/cancel")
def cancel_delivery(delivery_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    delivery = db.get(Delivery, delivery_id)
    if not delivery:
        raise HTTPException(404, "delivery not found")
    delivery.status = "CANCELLED"
    for handoff in db.scalars(select(Handoff).where(Handoff.delivery_id == delivery_id)):
        if handoff.state != "COMMITTED":
            handoff.state = "CANCELLED"
    db.commit()
    return {"status": "cancelled"}


@app.get("/api/deliveries/{delivery_id}/events")
def delivery_events(delivery_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    events = db.scalars(
        select(SystemEvent)
        .where(SystemEvent.entity_id == delivery_id)
        .order_by(SystemEvent.timestamp)
    )
    return [serialize(item) for item in events]


@app.get("/api/packages/{package_id}/custody")
def custody(package_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    events = db.scalars(
        select(CustodyEvent)
        .where(CustodyEvent.package_id == package_id)
        .order_by(CustodyEvent.timestamp)
    )
    return [serialize(item) for item in events]


@app.get("/api/handoffs")
def handoffs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [serialize(item) for item in db.scalars(select(Handoff).order_by(Handoff.expires_at))]


@app.get("/api/system/events")
def system_events(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    items = db.scalars(select(SystemEvent).order_by(SystemEvent.timestamp.desc()).limit(100))
    return [serialize(item) for item in items]


@app.post("/api/demo/start")
def demo_start(db: Session = Depends(get_db)) -> dict[str, Any]:
    return create_delivery(DeliveryCreate(), db)


@app.post("/api/demo/reset")
def demo_reset(db: Session = Depends(get_db)) -> dict[str, str]:
    for model in [CustodyEvent, SystemEvent, Handoff, Mission, DeliverySegment, Delivery]:
        db.execute(delete(model))
    package = db.get(Package, "package_1")
    if package:
        package.current_waypoint = "storage_shelf_1"
        package.current_custodian_robot_id = None
        package.status = "WAITING"
    for seed_data in ROBOT_SEEDS:
        robot = db.get(Robot, seed_data["id"])
        if robot:
            position = cast(dict[str, Any], seed_data["position"])
            robot.position = {"x": float(position["x"]), "y": float(position["y"])}
            robot.active_mission_id = None
            robot.operating_state = "IDLE"
            robot.battery = 100
    db.commit()
    return {"status": "reset"}


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket) -> None:
    await websocket.accept()
    hub.clients.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.clients.discard(websocket)
