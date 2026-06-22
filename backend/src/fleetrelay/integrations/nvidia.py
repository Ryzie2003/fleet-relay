from typing import Any

import httpx


class MissionDispatchAdapter:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    async def submit(self, robot: str, mission_tree: list[dict[str, Any]]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/mission",
                json={"robot": robot, "mission_tree": mission_tree},
            )
            response.raise_for_status()
            return response.json()


class MissionControlAdapter:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    async def submit(self, mission: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{self.base_url}/api/v1/mission/submit_mission", json=mission
            )
            response.raise_for_status()
            return response.json()

