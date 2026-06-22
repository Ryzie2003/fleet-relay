import pytest
from fastapi import HTTPException

from fleetrelay.api.app import facility, health, robot
from fleetrelay.infrastructure.database import SessionLocal

def test_health_and_facility_endpoints():
    assert health()["status"] == "healthy"
    assert "handoff_a" in facility()["waypoints"]


def test_unknown_robot_returns_404():
    with SessionLocal() as db, pytest.raises(HTTPException) as error:
        robot("missing", db)
    assert error.value.status_code == 404
