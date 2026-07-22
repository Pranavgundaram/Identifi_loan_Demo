"""asyncio.Queue-based event bus, keyed by run_id, feeding the SSE stream later.
Events are buffered (never dropped) so a client that connects a few hundred ms
late still sees every event for a run, in order.
"""

import asyncio
import time
from typing import Any


class EventBus:
    def __init__(self) -> None:
        self._queues: dict[str, asyncio.Queue] = {}

    def _queue_for(self, run_id: str) -> asyncio.Queue:
        if run_id not in self._queues:
            self._queues[run_id] = asyncio.Queue()
        return self._queues[run_id]

    async def emit(self, run_id: str, event_type: str, node: str | None = None, payload: Any = None) -> None:
        event = {
            "type": event_type,
            "run_id": run_id,
            "node": node,
            "timestamp": time.time(),
            "payload": payload,
        }
        await self._queue_for(run_id).put(event)

    async def drain(self, run_id: str):
        """Async generator yielding events for a run until a 'done'/'error' sentinel."""
        queue = self._queue_for(run_id)
        while True:
            event = await queue.get()
            yield event
            if event["type"] in ("done", "error"):
                break

    def close(self, run_id: str) -> None:
        self._queues.pop(run_id, None)


event_bus = EventBus()
