// Where everything sits in the 3D scene. Pure functions, no three.js, so they are easy to test.
//
// Seen from above (x to the right, z towards the viewer):
//
//                                   ┌── Blue zone (z < 0) ──────────────┐
//                                   │  [worker]        [worker2]        │
//   Users ──── app-live gateway ─── points ─┤                           │
//                                   │  [worker]        [worker2]        │
//                                   └── Green zone (z > 0) ─────────────┘
//          app-preview gateway (in front, smoke tests go through here)

import type { PodView } from '../net/types'

export type Vec3 = [number, number, number]
export type SlotName = 'blue' | 'green'

export const USERS_POS: Vec3 = [-9, 0.6, 0]
export const LIVE_GATEWAY_POS: Vec3 = [-3.6, 0.6, 0]
export const PREVIEW_GATEWAY_POS: Vec3 = [-3.6, 0.35, 6.4]

const ZONE_CENTER_X = 4.6
const ZONE_Z = 3.7
const PLATFORM_SPACING = 3.9
export const PLATFORM_HALF_WIDTH = 1.6
const POD_SPACING = 1.15
const PODS_PER_ROW = 3
export const POD_Y = 0.45
const UNSCHEDULED = 'unscheduled'

export function slotZoneCenter(slot: SlotName): Vec3 {
  return [ZONE_CENTER_X, 0, slot === 'blue' ? -ZONE_Z : ZONE_Z]
}

/** Where traffic enters a slot zone: the middle of its left edge. Beams and particles aim here. */
export function zoneEntry(slot: SlotName, y: number): Vec3 {
  const [x, , z] = slotZoneCenter(slot)
  return [x - 4.4, y, z]
}

const isSlot = (slot: string): slot is SlotName => slot === 'blue' || slot === 'green'

/** Every node seen in any pod, sorted, so both zones show the same platforms in the same order. */
function knownNodes(pods: PodView[]): string[] {
  return [...new Set(pods.map((p) => p.node ?? UNSCHEDULED))].sort()
}

function platformPos(slot: SlotName, index: number, count: number): Vec3 {
  const [cx, , cz] = slotZoneCenter(slot)
  return [cx + (index - (count - 1) / 2) * PLATFORM_SPACING, 0, cz]
}

export interface Platform {
  slot: SlotName
  node: string
  pos: Vec3
}

/** One platform per worker node in each slot zone. */
export function nodePlatforms(pods: PodView[]): Platform[] {
  const nodes = knownNodes(pods)
  const platforms: Platform[] = []
  for (const slot of ['blue', 'green'] as const) {
    nodes.forEach((node, i) => platforms.push({ slot, node, pos: platformPos(slot, i, nodes.length) }))
  }
  return platforms
}

/** Position of each pod: its slot's zone, then its node's platform, then a small grid by name. */
export function layoutPods(pods: PodView[]): Map<string, Vec3> {
  const nodes = knownNodes(pods)
  const groups = new Map<string, PodView[]>()
  for (const pod of pods) {
    if (!isSlot(pod.slot)) continue
    const key = `${pod.slot}|${pod.node ?? UNSCHEDULED}`
    groups.set(key, [...(groups.get(key) ?? []), pod])
  }

  const positions = new Map<string, Vec3>()
  for (const [key, group] of groups) {
    const [slot, node] = key.split('|') as [SlotName, string]
    const [px, , pz] = platformPos(slot, nodes.indexOf(node), nodes.length)
    const sorted = [...group].sort((a, b) => a.name.localeCompare(b.name))
    const rows = Math.ceil(sorted.length / PODS_PER_ROW)
    sorted.forEach((pod, i) => {
      const col = i % PODS_PER_ROW
      const row = Math.floor(i / PODS_PER_ROW)
      const inRow = Math.min(PODS_PER_ROW, sorted.length - row * PODS_PER_ROW)
      positions.set(pod.name, [
        px + (col - (inRow - 1) / 2) * POD_SPACING,
        POD_Y,
        pz + (row - (rows - 1) / 2) * POD_SPACING,
      ])
    })
  }
  return positions
}
