import type { ClusterState, Stats } from '../net/types'
import { readyCount } from '../net/reducer'

export function OutageBanner({ cluster, stats }: { cluster: ClusterState | null; stats: Stats | null }) {
  const slot = cluster?.live?.slot
  const why =
    readyCount(cluster, slot) === 0
      ? `The live slot (${slot}) has no ready pods.`
      : `Only ${stats?.success_pct.toFixed(0)}% of requests are succeeding.`
  return (
    <div
      role="alert"
      className="absolute inset-x-0 top-0 z-10 flex flex-wrap items-baseline gap-x-4 gap-y-1 bg-fail px-5 py-3 text-white animate-outage-blink"
    >
      <strong className="font-cond text-step-2 font-bold">Outage: users are getting errors</strong>
      <span>{why} Roll back or reset to recover.</span>
    </div>
  )
}
