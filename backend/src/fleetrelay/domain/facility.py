WAYPOINTS = {
    "storage_shelf_1": {"x": 80.0, "y": 180.0, "zone": "storage"},
    "storage_entry": {"x": 220.0, "y": 180.0, "zone": "storage"},
    "handoff_a": {"x": 330.0, "y": 180.0, "zone": "storage"},
    "corridor_mid": {"x": 500.0, "y": 180.0, "zone": "corridor"},
    "handoff_b": {"x": 670.0, "y": 180.0, "zone": "corridor"},
    "secure_entry": {"x": 760.0, "y": 180.0, "zone": "secure"},
    "secure_room_1": {"x": 900.0, "y": 180.0, "zone": "secure"},
}

PATHS = {
    ("storage_shelf_1", "handoff_a"): ["storage_shelf_1", "storage_entry", "handoff_a"],
    ("handoff_a", "handoff_b"): ["handoff_a", "corridor_mid", "handoff_b"],
    ("handoff_b", "secure_room_1"): ["handoff_b", "secure_entry", "secure_room_1"],
}

ROBOT_SEEDS = [
    {
        "id": "storage_robot_1",
        "serial_number": "storage_robot_1",
        "zone": "storage",
        "capabilities": ["transport", "pickup", "offer_handoff"],
        "position": {"x": 80.0, "y": 180.0},
    },
    {
        "id": "corridor_robot_1",
        "serial_number": "corridor_robot_1",
        "zone": "corridor",
        "capabilities": ["transport", "accept_handoff", "offer_handoff"],
        "position": {"x": 330.0, "y": 180.0},
    },
    {
        "id": "corridor_robot_2",
        "serial_number": "corridor_robot_2",
        "zone": "corridor",
        "capabilities": ["transport", "accept_handoff", "offer_handoff"],
        "position": {"x": 500.0, "y": 220.0},
    },
    {
        "id": "secure_robot_1",
        "serial_number": "secure_robot_1",
        "zone": "secure",
        "capabilities": ["transport", "accept_handoff", "secure_delivery"],
        "position": {"x": 670.0, "y": 180.0},
    },
]
