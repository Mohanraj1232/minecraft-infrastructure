import asyncio

import docker
import docker.errors

CONTAINER_NAME = "minecraft"
STOP_TIMEOUT = 120


class MinecraftController:
    def __init__(self) -> None:
        self._client: docker.DockerClient | None = None

    def _get_client(self) -> docker.DockerClient:
        if self._client is None:
            self._client = docker.DockerClient(
                base_url="unix:///var/run/docker.sock"
            )
        return self._client

    def _sync_get_status(self) -> dict:
        try:
            client = self._get_client()
            container = client.containers.get(CONTAINER_NAME)
            container.reload()
            attrs = container.attrs
            state = attrs.get("State", {})
            return {
                "container_exists": True,
                "state": state.get("Status", "unknown"),
                "running": state.get("Running", False),
                "started_at": state.get("StartedAt", ""),
                "finished_at": state.get("FinishedAt", ""),
                "image": attrs.get("Config", {}).get("Image", ""),
                "health": state.get("Health", {}).get("Status")
                if "Health" in state
                else None,
            }
        except docker.errors.NotFound:
            return {
                "container_exists": False,
                "state": "not_found",
                "running": False,
                "started_at": "",
                "finished_at": "",
                "image": "",
                "health": None,
            }
        except docker.errors.DockerException as exc:
            return {
                "container_exists": False,
                "state": "error",
                "running": False,
                "started_at": "",
                "finished_at": "",
                "image": "",
                "health": None,
                "error": str(exc),
            }

    def _sync_start(self) -> dict:
        client = self._get_client()
        container = client.containers.get(CONTAINER_NAME)
        container.start()
        container.reload()
        return {"action": "start", "state": container.status}

    def _sync_stop(self) -> dict:
        client = self._get_client()
        container = client.containers.get(CONTAINER_NAME)
        container.stop(timeout=STOP_TIMEOUT)
        container.reload()
        return {"action": "stop", "state": container.status}

    def _sync_restart(self) -> dict:
        client = self._get_client()
        container = client.containers.get(CONTAINER_NAME)
        container.restart(timeout=STOP_TIMEOUT)
        container.reload()
        return {"action": "restart", "state": container.status}

    def _sync_get_logs(self, tail: int = 100) -> str:
        client = self._get_client()
        container = client.containers.get(CONTAINER_NAME)
        logs = container.logs(tail=tail, timestamps=True)
        return logs.decode("utf-8", errors="replace")

    async def get_status(self) -> dict:
        return await asyncio.to_thread(self._sync_get_status)

    async def start(self) -> dict:
        return await asyncio.to_thread(self._sync_start)

    async def stop(self) -> dict:
        return await asyncio.to_thread(self._sync_stop)

    async def restart(self) -> dict:
        return await asyncio.to_thread(self._sync_restart)

    async def get_logs(self, tail: int = 100) -> str:
        return await asyncio.to_thread(self._sync_get_logs, tail)


controller = MinecraftController()
