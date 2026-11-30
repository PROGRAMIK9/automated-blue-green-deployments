"""Real traffic: a steady stream of HTTP requests to the live Service.

Every request opens a NEW connection (no keep-alive). kube-proxy picks a pod per
connection, so a reused connection would keep hitting the old pods after a switch
and the dashboard would not show the switch.
"""

import asyncio
import time
from collections.abc import Callable

import httpx

from app.config import LIVE_URL, LOAD_RATE
from app.models import RequestResult, Stats


def make_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        limits=httpx.Limits(max_keepalive_connections=0),
        headers={"Connection": "close"},
        timeout=1.0,
        transport=transport,
    )


async def probe(client: httpx.AsyncClient, url: str) -> RequestResult:
    """Send one request and describe what happened."""
    started = time.time()
    status = None
    body: dict = {}
    error = None
    try:
        response = await client.get(url)
        status = response.status_code
        try:
            parsed = response.json()
            body = parsed if isinstance(parsed, dict) else {}
        except ValueError:
            body = {}
        if status != 200:
            error = f"http {status}"
    except httpx.TimeoutException:
        error = "timeout"
    except httpx.ConnectError:
        error = "refused"
    except httpx.HTTPError as exc:
        error = type(exc).__name__
    return RequestResult(
        ts=started,
        ok=error is None,
        status=status,
        slot=body.get("slot"),
        version=body.get("version"),
        pod=body.get("pod"),
        latency_ms=round((time.time() - started) * 1000, 1),
        error=error,
    )


def compute_stats(results: list[RequestResult], window_s: float) -> Stats:
    by_slot = {"blue": 0, "green": 0, "error": 0}
    for r in results:
        if r.ok and r.slot in ("blue", "green"):
            by_slot[r.slot] += 1
        elif not r.ok:
            by_slot["error"] += 1
    total = len(results)
    ok = sum(1 for r in results if r.ok)
    return Stats(
        rps=round(total / window_s, 1) if window_s > 0 else 0.0,
        success_pct=round(ok * 100 / total, 1) if total else 100.0,
        by_slot=by_slot,
    )


class LoadGenerator:
    """Sends `rate` requests per second to the live Service while `enabled`."""

    def __init__(self, publish_result: Callable[[RequestResult], None], rate: int = LOAD_RATE,
                 url: str = LIVE_URL):
        self.publish_result = publish_result
        self.rate = rate
        self.enabled = True
        self.url = url
        self._inflight: set[asyncio.Task] = set()

    async def _one(self, client: httpx.AsyncClient) -> None:
        self.publish_result(await probe(client, self.url))

    async def run(self) -> None:
        async with make_client() as client:
            next_tick = time.monotonic()
            while True:
                if self.enabled:
                    # Fire and forget, so slow responses don't lower the request rate.
                    task = asyncio.create_task(self._one(client))
                    self._inflight.add(task)
                    task.add_done_callback(self._inflight.discard)
                next_tick += 1 / max(self.rate, 1)
                await asyncio.sleep(max(0.0, next_tick - time.monotonic()))
                if next_tick < time.monotonic() - 1:  # fell far behind (e.g. laptop slept)
                    next_tick = time.monotonic()
