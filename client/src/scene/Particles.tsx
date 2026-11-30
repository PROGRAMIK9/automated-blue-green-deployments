import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import { Color, Object3D, Vector3, type InstancedMesh } from 'three'
import type { RequestResult } from '../net/types'
import { FAIL, slotColor } from './colors'
import { LIVE_GATEWAY_POS, slotZoneCenter, USERS_POS, zoneEntry, type Vec3 } from './layout'

const MAX = 150
const TRAVEL_S = 0.8 // Users → gateway → zone → pod
const BURST_S = 0.35 // red flash where a failed request died
const RADIUS = 0.09

interface Particle {
  born: number
  path: Vector3[] // waypoints
  color: Color
  burst: boolean // ends in a red flash at the last waypoint
}

/** Point along a polyline, t in [0, 1], split evenly by segment. */
function along(path: Vector3[], t: number, out: Vector3): Vector3 {
  const segments = path.length - 1
  const s = Math.min(segments - 1, Math.floor(t * segments))
  return out.lerpVectors(path[s], path[s + 1], t * segments - s)
}

const v = (p: Vec3) => new Vector3(...p)

/**
 * One particle per real HTTP request the server sent. Successful requests travel to the pod
 * that answered, in its slot's colour. Requests that got no answer (refused, timeout) flash red
 * at the live gateway; requests answered with an error flash red at the pod that sent it.
 */
export function Particles({ recent, positions }: { recent: RequestResult[]; positions: Map<string, Vec3> }) {
  const mesh = useRef<InstancedMesh>(null)
  const clock = useThree((s) => s.clock)
  const seen = useRef(new WeakSet<RequestResult>())
  const particles = useRef<Particle[]>([])
  const scratch = useMemo(() => ({ o: new Object3D(), p: new Vector3(), red: new Color(FAIL) }), [])

  useEffect(() => {
    const now = clock.elapsedTime
    for (const r of recent) {
      if (seen.current.has(r)) continue
      seen.current.add(r)
      const users = v(USERS_POS)
      const gateway = v(LIVE_GATEWAY_POS)
      let path: Vector3[]
      if (!r.pod && !r.ok) {
        path = [users, gateway] // never got an answer: dies at the gateway
      } else {
        const slot = r.slot === 'green' ? 'green' : 'blue'
        const target = (r.pod && positions.get(r.pod)) || slotZoneCenter(slot)
        path = [users, gateway, v(zoneEntry(slot, LIVE_GATEWAY_POS[1])), v([target[0], target[1] + 0.45, target[2]])]
      }
      particles.current.push({ born: now, path, color: new Color(slotColor(r.slot)), burst: !r.ok })
    }
    if (particles.current.length > MAX) particles.current.splice(0, particles.current.length - MAX)
  }, [recent, positions, clock])

  useFrame(() => {
    const m = mesh.current
    if (!m) return
    const now = clock.elapsedTime
    const { o, p, red } = scratch
    particles.current = particles.current.filter((q) => now - q.born < TRAVEL_S + (q.burst ? BURST_S : 0))
    for (let i = 0; i < MAX; i++) {
      const q = particles.current[i]
      if (!q) {
        o.scale.setScalar(0)
        o.updateMatrix()
        m.setMatrixAt(i, o.matrix)
        continue
      }
      const age = now - q.born
      if (age < TRAVEL_S) {
        along(q.path, age / TRAVEL_S, p)
        o.position.copy(p)
        o.scale.setScalar(1)
        m.setColorAt(i, q.burst && q.path.length === 2 ? red : q.color)
      } else {
        const k = (age - TRAVEL_S) / BURST_S // 0 → 1
        o.position.copy(q.path[q.path.length - 1])
        o.scale.setScalar(1 + k * 3.5)
        m.setColorAt(i, red)
      }
      o.updateMatrix()
      m.setMatrixAt(i, o.matrix)
    }
    m.instanceMatrix.needsUpdate = true
    if (m.instanceColor) m.instanceColor.needsUpdate = true
  })

  return (
    <instancedMesh ref={mesh} args={[undefined, undefined, MAX]} frustumCulled={false}>
      <sphereGeometry args={[RADIUS, 10, 10]} />
      <meshBasicMaterial toneMapped={false} />
    </instancedMesh>
  )
}
