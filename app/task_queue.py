from __future__ import annotations

import asyncio
import logging

from .database import TaskStore
from .orchestrator_client import OrchestratorClient

logger = logging.getLogger(__name__)


class TaskQueue:
    def __init__(
        self,
        store: TaskStore,
        client: OrchestratorClient,
        worker_count: int,
    ) -> None:
        self.store = store
        self.client = client
        self.worker_count = max(0, worker_count)
        self._wake = asyncio.Event()
        self._stop = asyncio.Event()
        self._runners: list[asyncio.Task[None]] = []

    async def start(self) -> None:
        resumed = self.store.reset_interrupted()
        if resumed:
            logger.info("Re-queued %s interrupted tasks", resumed)
        self._runners = [
            asyncio.create_task(self._run(index), name=f"task-runner-{index}")
            for index in range(self.worker_count)
        ]
        self.notify()

    async def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        for runner in self._runners:
            runner.cancel()
        await asyncio.gather(*self._runners, return_exceptions=True)

    def notify(self) -> None:
        self._wake.set()

    async def _run(self, index: int) -> None:
        logger.info("Background runner %s started", index)
        while not self._stop.is_set():
            task = self.store.claim_next()
            if task is None:
                self._wake.clear()
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    pass
                continue

            try:
                result = await self.client.execute(task["prompt"], task["worker"])
                self.store.complete(task["id"], result)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("Task %s failed", task["id"])
                self.store.fail(task["id"], str(exc))
