import { lazy, Suspense, type ReactNode } from 'react'
import { isOutage } from './net/reducer'
import { useBackend } from './net/useBackend'
import { OutageBanner } from './ui/OutageBanner'
import { RouteLamp } from './ui/RouteLamp'
import { RunLog } from './ui/RunLog'
import { ScenarioPanel } from './ui/ScenarioPanel'
import { StatsBar } from './ui/StatsBar'

// three.js is large: load the 3D scene in its own chunk.
const Scene = lazy(() => import('./scene/Scene').then((m) => ({ default: m.Scene })))

export default function App() {
  const state = useBackend()
  const cluster = state.cluster
  const clusterReady = !!cluster?.reachable && !!cluster.live?.slot

  return (
    <div
      className="grid gap-4 p-4 max-[1100px]:grid-cols-1 min-[1101px]:h-screen min-[1101px]:grid-cols-[minmax(0,1fr)_400px] min-[1101px]:grid-rows-[auto_minmax(0,1fr)]"
    >
      <header className="col-span-full flex flex-wrap items-center gap-x-8 gap-y-3 border-b-2 border-enamel-edge pb-3">
        <div>
          <h1 className="font-cond text-step-3 leading-none font-bold">Blue-Green Live</h1>
          <p className="text-step--1 text-ink-soft">Kubernetes traffic switching, driven by Ansible</p>
        </div>
        <RouteLamp cluster={cluster} />
        <p
          role="status"
          className={`flex items-center gap-2 text-step--1 min-[1101px]:ml-auto before:size-[9px] before:rounded-full before:content-[''] ${
            state.connected ? 'text-ink-soft before:bg-slot-green' : 'text-fail-ink before:bg-fail'
          }`}
        >
          {state.connected ? 'Connected to server' : 'Reconnecting to server…'}
        </p>
      </header>

      <main className="grid min-h-0 grid-rows-[minmax(0,1fr)_auto] gap-3">
        <div
          aria-label="Live traffic view"
          className="relative grid min-h-[360px] place-items-center overflow-hidden rounded-panel border-6 border-enamel-deep bg-stage text-stage-ink shadow-[inset_0_0_0_1px_var(--color-enamel-edge)]"
        >
          {isOutage(state) && <OutageBanner cluster={cluster} stats={state.stats} />}
          {state.connected && clusterReady && cluster ? (
            <Suspense fallback={<StageMessage>Loading the 3D view…</StageMessage>}>
              <Scene cluster={cluster} recent={state.recent} />
            </Suspense>
          ) : (
            <StageMessage>
              {!state.connected
                ? "Can't reach the control-panel server on port 8000. Start it, and this page reconnects on its own."
                : 'The cluster isn\'t running. Press “Set up cluster” to create it.'}
            </StageMessage>
          )}
        </div>
        <StatsBar stats={state.stats} live={cluster?.live ?? null} load={state.load} />
      </main>

      {/* Scenarios scroll on their own; the Ansible log stays pinned in view during a run. */}
      <aside className="flex min-h-0 flex-col gap-4">
        <div className="min-h-0 flex-1 pr-1 min-[1101px]:overflow-y-auto">
          <ScenarioPanel scenarios={state.scenarios} run={state.run} clusterReady={clusterReady} />
        </div>
        <div className="flex-none border-t-2 border-enamel-edge pt-3 pr-1 min-[1101px]:max-h-[48%] min-[1101px]:overflow-y-auto">
          <RunLog run={state.run} steps={state.steps} log={state.log} />
        </div>
      </aside>
    </div>
  )
}

function StageMessage({ children }: { children: ReactNode }) {
  return <p className="max-w-[44ch] p-6 text-center text-step-1 text-stage-dim">{children}</p>
}
