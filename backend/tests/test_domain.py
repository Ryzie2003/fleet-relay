from datetime import timedelta

from fleetrelay.domain.models import CustodyEvent, Delivery, Handoff, Package, Robot, now
from fleetrelay.domain.services import (
    commit_handoff,
    decompose_delivery,
    eligible,
    score_robot,
    transition_handoff,
)
from fleetrelay.infrastructure.database import SessionLocal


def test_delivery_decomposition():
    segments = decompose_delivery("delivery")
    assert [s.required_zone for s in segments] == ["storage", "corridor", "secure"]
    assert segments[1].required_capabilities == ["transport", "accept_handoff", "offer_handoff"]


def test_capability_filter_and_explainable_score():
    segment = decompose_delivery("delivery")[1]
    robot = Robot(
        id="r",
        serial_number="r",
        zone="corridor",
        capabilities=["transport", "accept_handoff", "offer_handoff"],
        position={"x": 330, "y": 180},
        connection_state="ONLINE",
        operating_state="IDLE",
        battery=40,
    )
    assert eligible(robot, segment)
    score = score_robot(robot, segment)
    assert score == {
        "distance": 0.0,
        "active_mission_penalty": 0.0,
        "low_battery_penalty": 40,
        "total": 40.0,
    }


def test_handoff_commit_is_idempotent():
    with SessionLocal() as db:
        package = Package(
            id="p", label="p", current_waypoint="handoff_a", current_custodian_robot_id="sender"
        )
        delivery = Delivery(
            id="d", package_id="p", source_waypoint="a", destination_waypoint="b"
        )
        handoff = Handoff(
            id="h",
            delivery_id="d",
            package_id="p",
            station_id="handoff_a",
            sender_robot_id="sender",
            receiver_robot_id="receiver",
            expires_at=now() + timedelta(minutes=1),
        )
        db.add_all([package, delivery, handoff])
        db.commit()
        transition_handoff(db, handoff, "offer")
        transition_handoff(db, handoff, "accept")
        commit_handoff(db, handoff)
        db.commit()
        assert package.current_custodian_robot_id == "receiver"
        assert handoff.state == "COMMITTED"
        assert db.query(CustodyEvent).count() == 1


def test_handoff_accept_can_arrive_before_offer():
    with SessionLocal() as db:
        package = Package(id="p", label="p", current_waypoint="handoff_a")
        delivery = Delivery(
            id="d", package_id="p", source_waypoint="a", destination_waypoint="b"
        )
        handoff = Handoff(
            id="h",
            delivery_id="d",
            package_id="p",
            station_id="handoff_a",
            sender_robot_id="sender",
            receiver_robot_id="receiver",
            expires_at=now() + timedelta(minutes=1),
        )
        db.add_all([package, delivery, handoff])
        db.commit()
        transition_handoff(db, handoff, "accept")
        assert handoff.state == "ACCEPTED"
        transition_handoff(db, handoff, "offer")
        assert handoff.state == "COMMITTED"
