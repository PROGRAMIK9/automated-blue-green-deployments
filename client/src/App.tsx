import { isOutage, readyCount } from './net/reducer'
import { useBackend } from './net/useBackend'
import { OutageBanner } from './ui/OutageBanner'
import { RouteLamp } from './ui/RouteLamp'
import { RunLog } from './ui/RunLog'
import { ScenarioPanel } from './ui/ScenarioPanel'
import { StatsBar } from './ui/StatsBar'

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
          <StagePlaceholder state={state} clusterReady={clusterReady} />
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

// Replaced by the 3D scene in Task 8.
function StagePlaceholder({ state, clusterReady }: { state: ReturnType<typeof useBackend>; clusterReady: boolean }) {
  const message = 'max-w-[44ch] p-6 text-center text-step-1 text-stage-dim'
  if (!state.connected)
    return <p className={message}>Can't reach the control-panel server on port 8000. Start it, and this page reconnects on its own.</p>
  if (!clusterReady) return <p className={message}>The cluster isn't running. Press “Set up cluster” to create it.</p>
  return (
    <div className="flex gap-12">
      {(['blue', 'green'] as const).map((slot) => (
        <div
          key={slot}
          className={`grid min-w-40 gap-1 rounded-panel border-2 p-5 font-cond text-step-2 ${
            slot === 'blue' ? 'border-slot-blue' : 'border-slot-green'
          }`}
        >
          <span>{slot === 'blue' ? 'Blue' : 'Green'}</span>
          <span>{readyCount(state.cluster, slot)} ready</span>
        </div>
      ))}
    </div>
  )
}
