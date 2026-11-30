import { describe, expect, test } from 'vitest'
import type { PodView } from '../../src/net/types'
import { layoutPods, nodePlatforms, PLATFORM_HALF_WIDTH, slotZoneCenter } from '../../src/scene/layout'

const pod = (name: string, slot: string, node: string | null = 'bluegreen-worker'): PodView => ({
  name, slot, version: 'v1', node, phase: 'ready', restarts: 0,
})

const PODS: PodView[] = [
  pod('app-blue-a', 'blue', 'bluegreen-worker'),
  pod('app-blue-b', 'blue', 'bluegreen-worker2'),
  pod('app-blue-c', 'blue', 'bluegreen-worker2'),
  pod('app-green-a', 'green', 'bluegreen-worker'),
  pod('app-green-b', 'green', 'bluegreen-worker2'),
  pod('app-green-c', 'green', 'bluegreen-worker'),
]

describe('layoutPods', () => {
  test('pods in different slots are in different zones', () => {
    const positions = layoutPods(PODS)
    const blueZ = slotZoneCenter('blue')[2]
    const greenZ = slotZoneCenter('green')[2]

    for (const p of PODS) {
      const [, , z] = positions.get(p.name)!
      const own = p.slot === 'blue' ? blueZ : greenZ
      const other = p.slot === 'blue' ? greenZ : blueZ
      expect(Math.abs(z - own)).toBeLessThan(Math.abs(z - other))
    }
  })

  test('positions stable across calls regardless of input order', () => {
    const a = layoutPods(PODS)
    const b = layoutPods([...PODS].reverse())

    for (const p of PODS) expect(b.get(p.name)).toEqual(a.get(p.name))
  })

  test('no two pods share a position', () => {
    const many = [...PODS, ...Array.from({ length: 5 }, (_, i) => pod(`app-blue-extra${i}`, 'blue', 'bluegreen-worker'))]

    const keys = [...layoutPods(many).values()].map((p) => p.join(','))

    expect(new Set(keys).size).toBe(many.length)
  })

  test('pods on same node share a platform', () => {
    const positions = layoutPods(PODS)
    const platforms = nodePlatforms(PODS)

    for (const p of PODS) {
      const platform = platforms.find((pl) => pl.node === p.node && pl.slot === p.slot)!
      const [x, , z] = positions.get(p.name)!
      expect(Math.abs(x - platform.pos[0])).toBeLessThanOrEqual(PLATFORM_HALF_WIDTH)
      expect(Math.abs(z - platform.pos[2])).toBeLessThanOrEqual(PLATFORM_HALF_WIDTH)
    }
  })

  test('every zone shows every known node, even with no pods there', () => {
    const onlyBlue = [pod('app-blue-a', 'blue', 'bluegreen-worker'), pod('app-blue-b', 'blue', 'bluegreen-worker2')]

    const platforms = nodePlatforms(onlyBlue)

    expect(platforms.map((p) => `${p.slot}/${p.node}`).sort()).toEqual([
      'blue/bluegreen-worker', 'blue/bluegreen-worker2', 'green/bluegreen-worker', 'green/bluegreen-worker2',
    ])
  })

  test('unscheduled pods get a place too', () => {
    const positions = layoutPods([pod('app-green-x', 'green', null)])

    expect(positions.get('app-green-x')).toBeDefined()
  })
})
