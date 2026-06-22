import asyncio

import httpx

from fleetrelay.integrations.nvidia import MissionControlAdapter, MissionDispatchAdapter


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"mission_id": "external-1"}


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, json):
        self.requests.append((url, json))
        return FakeResponse()


def test_mission_dispatch_adapter(monkeypatch):
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    result = asyncio.run(MissionDispatchAdapter("http://dispatch").submit("r1", [{"route": []}]))
    assert result["mission_id"] == "external-1"


def test_mission_control_adapter(monkeypatch):
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    result = asyncio.run(MissionControlAdapter("http://control").submit({"robot_name": "r1"}))
    assert result["mission_id"] == "external-1"

