# Client: Blue-Green Live dashboard

The browser dashboard for the blue-green demo, built with React, TypeScript, Vite and Tailwind CSS. The 3D traffic view uses Three.js.

It connects to the control-panel server (`server/`, port 8000) over one WebSocket. It shows:

- which slot is carrying traffic (the route lamps in the header);
- live traffic numbers (requests per second, success rate, where requests went);
- the scenario buttons, greyed out with a reason when they can't run;
- each step Ansible takes, as it happens.

## Commands

```bash
bun install      # once
bun run dev      # http://localhost:5173 (proxies /api and /ws to 127.0.0.1:8000)
bun run test     # unit tests (vitest)
bun run build    # type-check and production build
bun run lint     # oxlint
```

Start the server first (`cd ../server && uv run uvicorn app.api:app --port 8000`). If the server isn't running, the page says so and reconnects on its own.

## Layout

| Path | What it does |
|---|---|
| `src/net/types.ts` | Data shapes, mirroring `server/app/models.py` |
| `src/net/reducer.ts` | Turns server events into page state; decides when it's an outage |
| `src/net/useBackend.ts` | The WebSocket connection, with automatic reconnect |
| `src/net/api.ts` | Starting scenarios and switching test traffic on/off |
| `src/ui/` | Header route lamps, scenario buttons, Ansible log, traffic numbers, outage banner |
| `src/scene/` | The 3D view (three.js via React Three Fiber): users, gateways, slot zones, node platforms, pods, one particle per real request |
| `tests/` | Unit tests (vitest), mirroring `src/`: `tests/net/reducer.test.ts`, `tests/scene/layout.test.ts` |
| `src/index.css` | Design tokens (colours, type scale) as a Tailwind `@theme` |
