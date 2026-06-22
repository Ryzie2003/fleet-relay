from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from fleetrelay.infrastructure.database import Base


def uid() -> str:
    return str(uuid.uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class Robot(Base):
    __tablename__ = "robots"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    manufacturer: Mapped[str] = mapped_column(String, default="fleetrelay")
    serial_number: Mapped[str] = mapped_column(String, unique=True)
    zone: Mapped[str] = mapped_column(String)
    capabilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    position: Mapped[dict[str, float]] = mapped_column(JSON, default=lambda: {"x": 0, "y": 0})
    battery: Mapped[float] = mapped_column(Float, default=100)
    connection_state: Mapped[str] = mapped_column(String, default="OFFLINE")
    operating_state: Mapped[str] = mapped_column(String, default="IDLE")
    active_mission_id: Mapped[str | None] = mapped_column(String, nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Package(Base):
    __tablename__ = "packages"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    label: Mapped[str] = mapped_column(String)
    current_waypoint: Mapped[str] = mapped_column(String)
    current_custodian_robot_id: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="WAITING")


class Delivery(Base):
    __tablename__ = "deliveries"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    package_id: Mapped[str] = mapped_column(ForeignKey("packages.id"))
    source_waypoint: Mapped[str] = mapped_column(String)
    destination_waypoint: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DeliverySegment(Base):
    __tablename__ = "delivery_segments"
    __table_args__ = (UniqueConstraint("delivery_id", "sequence_number"),)
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    delivery_id: Mapped[str] = mapped_column(ForeignKey("deliveries.id"))
    sequence_number: Mapped[int] = mapped_column(Integer)
    source_waypoint: Mapped[str] = mapped_column(String)
    destination_waypoint: Mapped[str] = mapped_column(String)
    required_zone: Mapped[str] = mapped_column(String)
    required_capabilities: Mapped[list[str]] = mapped_column(JSON)
    assigned_robot_id: Mapped[str | None] = mapped_column(String, nullable=True)
    assignment_score: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    mission_id: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="PENDING")


class Mission(Base):
    __tablename__ = "missions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    robot_id: Mapped[str] = mapped_column(ForeignKey("robots.id"))
    segment_id: Mapped[str] = mapped_column(ForeignKey("delivery_segments.id"))
    mission_tree: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    external_mission_id: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="PENDING")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)


class Handoff(Base):
    __tablename__ = "handoffs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    delivery_id: Mapped[str] = mapped_column(ForeignKey("deliveries.id"))
    package_id: Mapped[str] = mapped_column(ForeignKey("packages.id"))
    station_id: Mapped[str] = mapped_column(String)
    sender_robot_id: Mapped[str] = mapped_column(String)
    receiver_robot_id: Mapped[str] = mapped_column(String)
    state: Mapped[str] = mapped_column(String, default="PENDING")
    offered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CustodyEvent(Base):
    __tablename__ = "custody_events"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    package_id: Mapped[str] = mapped_column(String)
    delivery_id: Mapped[str] = mapped_column(String)
    handoff_id: Mapped[str | None] = mapped_column(String, nullable=True)
    previous_custodian: Mapped[str | None] = mapped_column(String, nullable=True)
    new_custodian: Mapped[str | None] = mapped_column(String, nullable=True)
    event_type: Mapped[str] = mapped_column(String)
    idempotency_key: Mapped[str] = mapped_column(String, unique=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    event_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)


class SystemEvent(Base):
    __tablename__ = "system_events"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=uid)
    event_type: Mapped[str] = mapped_column(String)
    severity: Mapped[str] = mapped_column(String, default="INFO")
    entity_type: Mapped[str] = mapped_column(String)
    entity_id: Mapped[str] = mapped_column(String)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

