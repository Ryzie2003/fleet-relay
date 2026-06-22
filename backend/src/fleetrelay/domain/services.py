from __future__ import annotations

import math
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from fleetrelay.config import settings
from fleetrelay.domain.enums import HandoffState
from fleetrelay.domain.facility import PATHS, WAYPOINTS
from fleetrelay.domain.models import (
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


def decompose_delivery(delivery_id: str) -> list[DeliverySegment]:
    return [
        DeliverySegment(
            delivery_id=delivery_id,
            sequence_number=1,
            source_waypoint="storage_shelf_1",
            destination_waypoint="handoff_a",
            required_zone="storage",
            required_capabilities=["transport", "pickup", "offer_handoff"],
        ),
        DeliverySegment(
            delivery_id=delivery_id,
            sequence_number=2,
            source_waypoint="handoff_a",
            destination_waypoint="handoff_b",
            required_zone="corridor",
            required_capabilities=["transport", "accept_handoff", "offer_handoff"],
        ),
        DeliverySegment(
            delivery_id=delivery_id,
            sequence_number=3,
            source_waypoint="handoff_b",
            destination_waypoint="secure_room_1",
            required_zone="secure",
            required_capabilities=["transport", "accept_handoff", "secure_delivery"],
        ),
    ]


def distance(position: dict[str, float], waypoint: str) -> float:
    target = WAYPOINTS[waypoint]
    return round(
        math.hypot(
            position["x"] - cast(float, target["x"]),
            position["y"] - cast(float, target["y"]),
        ),
        2,
    )


def score_robot(robot: Robot, segment: DeliverySegment) -> dict[str, float]:
    distance_score = distance(robot.position, segment.source_waypoint)
    active_penalty = 1000.0 if robot.active_mission_id else 0.0
    battery = float(robot.battery)
    battery_penalty = round(max(0, 50 - battery) * 4, 2)
    return {
        "distance": distance_score,
        "active_mission_penalty": active_penalty,
        "low_battery_penalty": battery_penalty,
        "total": distance_score + active_penalty + battery_penalty,
    }


def eligible(robot: Robot, segment: DeliverySegment) -> bool:
    return (
        robot.zone == segment.required_zone
        and robot.connection_state == "ONLINE"
        and robot.operating_state == "IDLE"
        and robot.battery >= settings.minimum_battery
        and set(segment.required_capabilities).issubset(set(robot.capabilities))
    )


def assign_robot(db: Session, segment: DeliverySegment) -> Robot | None:
    candidates = [r for r in db.scalars(select(Robot)).all() if eligible(r, segment)]
    if not candidates:
        return None
    scored = [(score_robot(robot, segment), robot) for robot in candidates]
    breakdown, robot = min(scored, key=lambda item: (item[0]["total"], item[1].id))
    segment.assigned_robot_id = robot.id
    segment.assignment_score = breakdown
    segment.status = "ASSIGNED"
    return robot


def mission_tree(segment: DeliverySegment) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = [
        {"type": "route", "waypoints": PATHS[(segment.source_waypoint, segment.destination_waypoint)]}
    ]
    if segment.sequence_number == 1:
        tasks.insert(0, {"type": "action", "action": "pickup"})
        tasks.append({"type": "action", "action": "offerHandoff", "station": "handoff_a"})
    elif segment.sequence_number == 2:
        tasks.insert(0, {"type": "action", "action": "acceptHandoff", "station": "handoff_a"})
        tasks.append({"type": "action", "action": "offerHandoff", "station": "handoff_b"})
    else:
        tasks.insert(0, {"type": "action", "action": "acceptHandoff", "station": "handoff_b"})
        tasks.append({"type": "action", "action": "secureDelivery"})
    return tasks


def emit(db: Session, event_type: str, entity_type: str, entity_id: str, **payload: Any) -> None:
    db.add(
        SystemEvent(
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload,
        )
    )


def create_mission(db: Session, segment: DeliverySegment, robot: Robot) -> Mission:
    mission = Mission(robot_id=robot.id, segment_id=segment.id, mission_tree=mission_tree(segment))
    db.add(mission)
    db.flush()
    segment.mission_id = mission.id
    robot.active_mission_id = mission.id
    robot.operating_state = "RUNNING"
    emit(db, "MISSION_ASSIGNED", "mission", mission.id, robot_id=robot.id, segment_id=segment.id)
    return mission


def transition_handoff(db: Session, handoff: Handoff, signal: str) -> Handoff:
    if handoff.state in {"COMMITTED", "FAILED", "EXPIRED", "CANCELLED"}:
        return handoff
    if signal == "offer" and handoff.state in {"PENDING", "ACCEPTED"}:
        if handoff.state == "PENDING":
            handoff.state = HandoffState.OFFERED
        handoff.offered_at = now()
    elif signal == "accept" and handoff.state in {"PENDING", "OFFERED"}:
        handoff.state = HandoffState.ACCEPTED
        handoff.accepted_at = now()
    elif signal not in {"offer", "accept"}:
        raise ValueError(f"unknown signal: {signal}")
    if handoff.offered_at and handoff.accepted_at:
        commit_handoff(db, handoff)
    emit(db, "HANDOFF_TRANSITION", "handoff", handoff.id, state=handoff.state)
    return handoff


def commit_handoff(db: Session, handoff: Handoff) -> Handoff:
    key = f"handoff:{handoff.id}:commit"
    package = db.get(Package, handoff.package_id)
    if package is None:
        raise ValueError("package not found")
    existing = db.scalar(select(CustodyEvent).where(CustodyEvent.idempotency_key == key))
    if existing:
        handoff.state = HandoffState.COMMITTED
        return handoff
    previous = package.current_custodian_robot_id
    package.current_custodian_robot_id = handoff.receiver_robot_id
    package.current_waypoint = handoff.station_id
    handoff.state = HandoffState.COMMITTED
    handoff.committed_at = now()
    db.add(
        CustodyEvent(
            package_id=package.id,
            delivery_id=handoff.delivery_id,
            handoff_id=handoff.id,
            previous_custodian=previous,
            new_custodian=handoff.receiver_robot_id,
            event_type="HANDOFF_COMMITTED",
            idempotency_key=key,
            event_metadata={"station_id": handoff.station_id},
        )
    )
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return handoff
    return handoff


def make_handoff(
    db: Session,
    delivery: Delivery,
    package: Package,
    station: str,
    sender: str,
    receiver: str,
) -> Handoff:
    handoff = Handoff(
        delivery_id=delivery.id,
        package_id=package.id,
        station_id=station,
        sender_robot_id=sender,
        receiver_robot_id=receiver,
        expires_at=now() + timedelta(seconds=settings.handoff_timeout_seconds),
    )
    db.add(handoff)
    return handoff
