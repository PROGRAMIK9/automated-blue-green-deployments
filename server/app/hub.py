"""Fan events out to every connected browser.

Each WebSocket gets its own queue. `publish` is synchronous, so the watcher thread
callback, the runner and the load generator can all call it. A browser that falls too
far behind is dropped (it reconnects and gets a fresh snapshot).
"""

import asyncio
import time
from collections import deque

from fastapi.encoders import jsonable_encoder

from app.loadgen import compute_stats
from app.models import RequestResult

QUEUE_LIMIT = 2000
REQUESTS_EVERY_S = 0.1
STATS_EVERY_S = 1.0
STATS_WINDOW_S = 1.0


class Hub:
    def __init__(self):
        self._queues: set[asyncio.Queue] = set()
        self._pending: list[RequestResult] = []
        self._recent: deque[RequestResult] = deque()

    def connect(self, ws=None) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_LIMIT)
        self._queues.add(queue)
        return queue

    def disconnect(self, queue: asyncio.Queue) -> None:
        self._queues.discard(queue)

    def publish(self, event: dict) -> None:
        data = jsonable_encoder(event)
        for queue in list(self._queues):
            try:
                queue.put_nowait(data)
            except asyncio.QueueFull:
                self._queues.discard(queue)  # too slow: drop; the browser will reconnect

    def add_result(self, result: RequestResult) -> None:
        self._pending.append(result)
        self._recent.append(result)

    def stats_now(self):
        cutoff = time.time() - STATS_WINDOW_S
        while self._recent and self._recent[0].ts < cutoff:
            self._recent.popleft()
        return compute_stats(list(self._recent), STATS_WINDOW_S)

    async def flush_loop(self) -> None:
        last_stats = time.monotonic()
        while True:
            await asyncio.sleep(REQUESTS_EVERY_S)
            if self._pending:
                items, self._pending = self._pending, []
                self.publish({"type": "requests", "items": items})
            if time.monotonic() - last_stats >= STATS_EVERY_S:
                last_stats = time.monotonic()
                self.publish({"type": "stats", "stats": self.stats_now()})
