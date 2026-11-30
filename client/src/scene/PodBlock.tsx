import { useFrame } from '@react-three/fiber'
import { useRef } from 'react'
import { Color, MathUtils, type Group, type MeshStandardMaterial } from 'three'
import type { PodView } from '../net/types'
import { FAIL, IDLE, slotColor, STAGE_DIM } from './colors'
import { Label } from './Label'
import type { Vec3 } from './layout'

const SIZE = 0.62
const PHASE_WORD: Record<PodView['phase'], string | null> = {
  ready: null,
  starting: 'starting',
  pending: 'pending',
  crashloop: 'crashing',
  imagefail: 'no image',
  terminating: 'stopping',
}

const shortName = (name: string) => name.slice(-5)

/** One pod: a block on its node's platform, coloured and animated by its phase. */
export function PodBlock({ pod, target }: { pod: PodView; target: Vec3 }) {
  const group = useRef<Group>(null)
  const material = useRef<MeshStandardMaterial>(null)
  const born = useRef(true)
  const base = new Color(slotColor(pod.slot))
  const fail = new Color(FAIL)
  const idle = new Color(IDLE)

  useFrame((state, dt) => {
    const g = group.current
    const m = material.current
    if (!g || !m) return
    if (born.current) {
      g.position.set(target[0], -0.6, target[2]) // new pods rise out of the platform
      born.current = false
    }
    const t = state.clock.elapsedTime
    const y = pod.phase === 'terminating' ? -0.5 : target[1]
    g.position.x = MathUtils.damp(g.position.x, target[0], 6, dt)
    g.position.y = MathUtils.damp(g.position.y, y, pod.phase === 'terminating' ? 1.5 : 5, dt)
    g.position.z = MathUtils.damp(g.position.z, target[2], 6, dt)

    let color = base
    let glow = 0.55
    let opacity = 1
    switch (pod.phase) {
      case 'starting':
        opacity = 0.45
        glow = 0.15
        break
      case 'pending':
        color = idle
        glow = 0.2 + 0.2 * Math.sin(t * 5)
        opacity = 0.7
        break
      case 'crashloop':
        color = Math.floor(t * 3) % 2 ? fail : idle
        glow = 0.7
        break
      case 'imagefail':
        color = fail
        glow = 0.35
        opacity = 0.85
        break
      case 'terminating':
        opacity = 0.25
        glow = 0.05
        break
    }
    m.color.copy(color)
    m.emissive.copy(color)
    m.emissiveIntensity = glow
    m.opacity = MathUtils.damp(m.opacity, opacity, 6, dt)
  })

  const word = PHASE_WORD[pod.phase]
  const bad = pod.phase === 'crashloop' || pod.phase === 'imagefail'
  return (
    <group ref={group}>
      <mesh>
        <boxGeometry args={[SIZE, SIZE, SIZE]} />
        <meshStandardMaterial ref={material} transparent roughness={0.5} />
      </mesh>
      <Label
        position={[0, -0.45, 0.5]}
        lines={[
          { text: pod.version, size: 0.32, bold: true },
          { text: shortName(pod.name), size: 0.26, color: STAGE_DIM },
          ...(word ? [{ text: pod.phase === 'imagefail' ? `! ${word}` : word, size: 0.3, bold: bad, color: bad ? FAIL : STAGE_DIM }] : []),
        ]}
      />
    </group>
  )
}
