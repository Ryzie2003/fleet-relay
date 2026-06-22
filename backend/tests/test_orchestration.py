from sqlalchemy import select

from fleetrelay.api.app import (
    create_delivery,
    finish_mission,
    process_action,
    recover_robot,
    seed,
)
from fleetrelay.domain.models import CustodyEvent, Delivery, DeliverySegment, Handoff, Mission, Robot
from fleetrelay.domain.schemas import DeliveryCreate
from fleetrelay.domain.services import create_mission
from fleetrelay.infrastructure.database import SessionLocal


def make_online(db):
    seed(db)
    for robot in db.scalars(select(Robot)):
        robot.connection_state = "ONLINE"
        robot.operating_state = "IDLE"
    db.commit()


def test_delivery_assigns_each_zone_and_exposes_score():
    with SessionLocal() as db:
        make_online(db)
        result = create_delivery(DeliveryCreate(), db)
        assert [segment["assigned_robot_id"] for segment in result["segments"]] == [
            "storage_robot_1",
            "corridor_robot_1",
            "secure_robot_1",
        ]
        assert all(segment["assignment_score"]["total"] >= 0 for segment in result["segments"])


def test_corridor_failure_reassigns_segment_and_rebuilds_handoffs():
    with SessionLocal() as db:
        make_online(db)
        result = create_delivery(DeliveryCreate(), db)
        segment = db.scalar(
            select(DeliverySegment).where(
                DeliverySegment.delivery_id == result["id"],
                DeliverySegment.sequence_number == 2,
            )
        )
        corridor = db.get(Robot, "corridor_robot_1")
        mission = create_mission(db, segment, corridor)
        segment.mission_id = mission.id
        segment.status = "RUNNING"
        db.commit()

        recover_robot(db, corridor)
        db.refresh(segment)
        assert segment.assigned_robot_id == "corridor_robot_2"
        recovery_handoff = db.scalar(
            select(Handoff).where(
                Handoff.delivery_id == result["id"],
                Handoff.station_id == "handoff_a",
                Handoff.receiver_robot_id == "corridor_robot_2",
            )
        )
        assert recovery_handoff is not None
        assert recovery_handoff.state == "OFFERED"
        assert db.query(CustodyEvent).count() == 0


def test_successful_three_robot_delivery():
    with SessionLocal() as db:
        make_online(db)
        result = create_delivery(DeliveryCreate(), db)

        for sequence, actions in [
            (1, [("pickup", "pickup"), ("offerHandoff", "handoff_a")]),
            (2, [("acceptHandoff", "handoff_a"), ("offerHandoff", "handoff_b")]),
            (3, [("acceptHandoff", "handoff_b"), ("secureDelivery", "secureDelivery")]),
        ]:
            segment = db.scalar(
                select(DeliverySegment).where(
                    DeliverySegment.delivery_id == result["id"],
                    DeliverySegment.sequence_number == sequence,
                )
            )
            mission = db.get(Mission, segment.mission_id)
            robot = db.get(Robot, mission.robot_id)
            for action_type, station in actions:
                process_action(
                    db,
                    mission,
                    {
                        "actionType": action_type,
                        "actionStatus": "FINISHED",
                        "resultDescription": station,
                    },
                )
            finish_mission(db, robot, "FINISHED")
            db.commit()

        delivery = db.get(Delivery, result["id"])
        assert delivery.status == "COMPLETED"
        assert [event.event_type for event in db.scalars(select(CustodyEvent))] == [
            "PICKED_UP",
            "HANDOFF_COMMITTED",
            "HANDOFF_COMMITTED",
            "DELIVERED",
        ]
