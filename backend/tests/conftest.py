import os

os.environ["FLEETRELAY_DATABASE_URL"] = "sqlite:///./test.db"
os.environ["FLEETRELAY_MQTT_ENABLED"] = "false"

import pytest
from sqlalchemy import delete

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
)
from fleetrelay.infrastructure.database import SessionLocal, engine


@pytest.fixture(autouse=True)
def database():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for model in [CustodyEvent, SystemEvent, Handoff, Mission, DeliverySegment, Delivery, Package, Robot]:
            db.execute(delete(model))
        db.commit()
    yield
    Base.metadata.drop_all(engine)
