from sqlalchemy import select

from fleetrelay.api.app import (
    create_delivery,
    finish_mission,
    on_mqtt_message,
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

        replacement_mission = db.get(Mission, segment.mission_id)
        process_action(
            db,
            replacement_mission,
            {
                "actionType": "acceptHandoff",
                "actionStatus": "FINISHED",
                "resultDescription": "handoff_a",
            },
        )
        db.commit()
        assert recovery_handoff.state == "COMMITTED"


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
        assert all(
            segment.status == "COMPLETED"
            for segment in db.scalars(
                select(DeliverySegment).where(DeliverySegment.delivery_id == result["id"])
            )
        )
        assert [event.event_type for event in db.scalars(select(CustodyEvent))] == [
            "PICKED_UP",
            "HANDOFF_COMMITTED",
            "HANDOFF_COMMITTED",
            "DELIVERED",
        ]


def test_repeated_terminal_actions_are_idempotent():
    with SessionLocal() as db:
        make_online(db)
        result = create_delivery(DeliveryCreate(), db)
        first = db.scalar(
            select(DeliverySegment).where(
                DeliverySegment.delivery_id == result["id"],
                DeliverySegment.sequence_number == 1,
            )
        )
        mission = db.get(Mission, first.mission_id)
        action = {
            "actionType": "pickup",
            "actionStatus": "FINISHED",
            "resultDescription": "pickup",
        }
        process_action(db, mission, action)
        db.commit()
        process_action(db, mission, action)
        db.commit()
        assert db.query(CustodyEvent).count() == 1


def test_reconnected_robot_without_mission_returns_to_idle():
    with SessionLocal() as db:
        make_online(db)
        robot = db.get(Robot, "corridor_robot_1")
        robot.connection_state = "OFFLINE"
        robot.operating_state = "ERROR"
        db.commit()

    on_mqtt_message(
        "fleetrelay/v2/fleetrelay/corridor_robot_1/connection",
        {"connectionState": "ONLINE"},
    )

    with SessionLocal() as db:
        robot = db.get(Robot, "corridor_robot_1")
        assert robot.connection_state == "ONLINE"
        assert robot.operating_state == "IDLE"
