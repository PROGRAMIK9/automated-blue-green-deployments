"""Sample app deployed into the Blue and Green slots.

The image knows its version. The slot (colour), pod and node names come from the
Kubernetes Deployment. Fault-injection switches let Ansible scenarios trigger
real failures:

- CRASH_ON_START: the process exits with code 1 before serving.
- SMOKE_FAIL: readiness passes, but `/` always returns 500.
- FAIL_AFTER_REQUESTS=N: after serving N real `/` requests, `/` returns 500.
  Probe endpoints and smoke-test requests (header `X-Bluegreen-Smoke: 1`)
  don't count toward N.
"""

import asyncio
import os
import random
import sys
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

SMOKE_HEADER = "x-bluegreen-smoke"
_TRUTHY = {"true", "1", "yes", "on"}


def _env_bool(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _TRUTHY


@dataclass
class Settings:
    version: str = "dev"
    slot: str = "unknown"
    pod: str = "unknown"
    node: str = "unknown"
    crash_on_start: bool = False
    smoke_fail: bool = False
    fail_after_requests: int = 0
    latency_ms: tuple[int, int] = (5, 20)

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            version=os.environ.get("APP_VERSION", "dev"),
            slot=os.environ.get("SLOT", "unknown"),
            pod=os.environ.get("POD_NAME", "unknown"),
            node=os.environ.get("NODE_NAME", "unknown"),
            crash_on_start=_env_bool("CRASH_ON_START"),
            smoke_fail=_env_bool("SMOKE_FAIL"),
            fail_after_requests=int(os.environ.get("FAIL_AFTER_REQUESTS", "0") or 0),
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    if settings.crash_on_start:
        print("CRASH_ON_START is set: exiting with code 1", file=sys.stderr, flush=True)
        raise SystemExit(1)

    app = FastAPI(title=f"bluegreen-app {settings.version}")
    counters = {"served": 0, "real": 0}

    def identity() -> dict:
        return {
            "version": settings.version,
            "slot": settings.slot,
            "pod": settings.pod,
            "node": settings.node,
            "served": counters["served"],
        }

    @app.get("/")
    async def root(request: Request):
        low, high = settings.latency_ms
        if high > 0:
            await asyncio.sleep(random.uniform(low, high) / 1000)

        counters["served"] += 1
        if request.headers.get(SMOKE_HEADER) != "1":
            counters["real"] += 1

        if settings.smoke_fail:
            return JSONResponse({"error": "SMOKE_FAIL is set", **identity()}, status_code=500)
        limit = settings.fail_after_requests
        if limit > 0 and counters["real"] > limit:
            return JSONResponse(
                {"error": f"failing after {limit} requests", **identity()}, status_code=500
            )
        return identity()

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    @app.get("/ready")
    async def ready():
        return {"status": "ready"}

    return app


def __getattr__(name: str):
    # Lazy `main:app` for uvicorn: build from the environment only when asked,
    # so importing this module in tests has no side effects.
    if name == "app":
        return create_app()
    raise AttributeError(name)
