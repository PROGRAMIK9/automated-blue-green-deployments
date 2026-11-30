import type { ClusterState } from '../net/types'
import { ANN } from '../net/types'
import { readyCount } from '../net/reducer'

const LIT_LAMP = {
  blue: 'bg-slot-blue shadow-[0_0_0_4px_rgb(59_130_246/0.25),0_0_18px_var(--color-slot-blue)]',
  green: 'bg-slot-green shadow-[0_0_0_4px_rgb(34_197_94/0.25),0_0_18px_var(--color-slot-green)]',
}

/** Signal-box style route indicator: which slot is carrying traffic right now. */
export function RouteLamp({ cluster }: { cluster: ClusterState | null }) {
  const liveSlot = cluster?.live?.slot ?? null
  const liveVersion = cluster?.live?.annotations[`${ANN}/live-version`] ?? ''
  const versionOf = (slot: string) => {
    if (slot === liveSlot) return liveVersion
    return cluster?.pods.find((p) => p.slot === slot && p.phase !== 'terminating')?.version ?? ''
  }

  return (
    <div aria-label="Traffic route" className="flex gap-2.5 max-[560px]:w-full max-[560px]:flex-col">
      {(['blue', 'green'] as const).map((slot) => {
        const lit = slot === liveSlot
        const ready = readyCount(cluster, slot)
        const desired = cluster?.replicas[slot] ?? 0
        return (
          <div
            key={slot}
            className={`grid min-w-[200px] grid-cols-[auto_1fr] items-center gap-x-3 rounded-panel border py-2 pr-4 pl-3 transition-colors duration-300 ${
              lit
                ? 'border-stage bg-stage text-stage-ink'
                : 'border-enamel-edge bg-enamel-deep shadow-[inset_0_2px_0_rgb(0_0_0/0.06)]'
            }`}
          >
            <span
              aria-hidden="true"
              className={`row-span-3 size-[30px] rounded-full transition-[background-color,box-shadow] duration-300 ${
                lit ? LIT_LAMP[slot] : 'bg-lamp-off shadow-[inset_0_-3px_0_rgb(0_0_0/0.18)]'
              }`}
            />
            <span className="font-cond text-step-2 leading-[1.05] font-bold">
              {slot === 'blue' ? 'Blue' : 'Green'} <span className="font-medium">{versionOf(slot)}</span>
            </span>
            <span className={`text-step--1 leading-tight ${lit ? 'font-semibold' : 'text-ink-soft'}`}>
              {lit ? 'Carrying traffic' : desired === 0 ? 'Switched off' : 'Standby'}
            </span>
            <span className={`text-step--1 leading-tight ${lit ? 'text-stage-dim' : 'text-ink-soft'}`}>
              {ready} of {desired} pods ready
            </span>
          </div>
        )
      })}
    </div>
  )
}
