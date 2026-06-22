import pytest
from fastapi import HTTPException

from fleetrelay.api.app import facility, health, robot, serialize
from fleetrelay.domain.models import CustodyEvent
from fleetrelay.infrastructure.database import SessionLocal

def test_health_and_facility_endpoints():
    assert health()["status"] == "healthy"
    assert "handoff_a" in facility()["waypoints"]


def test_unknown_robot_returns_404():
    with SessionLocal() as db, pytest.raises(HTTPException) as error:
        robot("missing", db)
    assert error.value.status_code == 404


def test_serialize_uses_mapped_attribute_for_metadata_column():
    event = CustodyEvent(
        package_id="p",
        delivery_id="d",
        event_type="TEST",
        idempotency_key="key",
        event_metadata={"source": "test"},
    )
    assert serialize(event)["event_metadata"] == {"source": "test"}
