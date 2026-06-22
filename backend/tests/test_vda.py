from datetime import datetime, timezone

from fleetrelay.domain.schemas import VDAOrder


def test_vda_order_validation():
    order = VDAOrder.model_validate(
        {
            "headerId": 1,
            "timestamp": datetime.now(timezone.utc),
            "manufacturer": "fleetrelay",
            "serialNumber": "robot",
            "orderId": "mission",
            "nodes": [
                {
                    "nodeId": "a",
                    "sequenceId": 0,
                    "nodePosition": {"x": 1, "y": 2, "mapId": "demo"},
                }
            ],
            "edges": [],
        }
    )
    assert order.version == "2.2.0"

