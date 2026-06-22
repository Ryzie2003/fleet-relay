from fleetrelay_simulator.main import load_config


def test_robot_config():
    config = load_config("configs/storage_robot_1.yaml")
    assert "offer_handoff" in config["capabilities"]

