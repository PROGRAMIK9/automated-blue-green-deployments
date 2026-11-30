import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { Color, MathUtils, Quaternion, Vector3, type Mesh, type MeshBasicMaterial } from 'three'
import { slotColor, STAGE_DIM, TRACK } from './colors'
import { Label } from './Label'
import { zoneEntry, type SlotName, type Vec3 } from './layout'

const UP = new Vector3(0, 1, 0)

/**
 * A beam from a gateway to a slot zone. When the slot changes, the far end swings across
 * (about 0.6 s) and the colour blends, like railway points changing.
 */
function Beam({ from, slot, radius, opacity }: { from: Vec3; slot: SlotName; radius: number; opacity: number }) {
  const mesh = useRef<Mesh>(null)
  const material = useRef<MeshBasicMaterial>(null)
  const start = useMemo(() => new Vector3(...from), [from])
  const end = useRef(new Vector3(...zoneEntry(slot, from[1])))
  const color = useRef(new Color(slotColor(slot)))
  const scratch = useMemo(() => ({ target: new Vector3(), mid: new Vector3(), dir: new Vector3(), q: new Quaternion(), c: new Color() }), [])

  useFrame((_, dt) => {
    if (!mesh.current || !material.current) return
    const k = 1 - Math.exp(-dt * 7)
    scratch.target.set(...zoneEntry(slot, from[1]))
    end.current.lerp(scratch.target, k)
    color.current.lerp(scratch.c.set(slotColor(slot)), k)
    scratch.dir.subVectors(end.current, start)
    const length = scratch.dir.length()
    scratch.mid.addVectors(start, end.current).multiplyScalar(0.5)
    mesh.current.position.copy(scratch.mid)
    mesh.current.quaternion.copy(scratch.q.setFromUnitVectors(UP, scratch.dir.normalize()))
    mesh.current.scale.set(1, length, 1)
    material.current.color.copy(color.current)
    material.current.opacity = MathUtils.damp(material.current.opacity, opacity, 4, dt)
  })

  return (
    <mesh ref={mesh}>
      <cylinderGeometry args={[radius, radius, 1, 12]} />
      <meshBasicMaterial ref={material} transparent opacity={opacity} toneMapped={false} />
    </mesh>
  )
}

export function Gateway({
  position,
  slot,
  label,
  sublabel,
  live,
}: {
  position: Vec3
  slot: SlotName | null
  label: string
  sublabel: string
  live: boolean
}) {
  return (
    <group>
      <mesh position={position}>
        <cylinderGeometry args={live ? [0.55, 0.55, 0.5, 6] : [0.38, 0.38, 0.3, 6]} />
        <meshStandardMaterial color={slot ? slotColor(slot) : TRACK} emissive={slot ? slotColor(slot) : TRACK} emissiveIntensity={live ? 0.5 : 0.2} />
      </mesh>
      {slot && <Beam from={position} slot={slot} radius={live ? 0.09 : 0.035} opacity={live ? 0.95 : 0.45} />}
      <Label
        position={[position[0], position[1] - 0.55, position[2] + 0.9]}
        lines={[
          { text: label, size: live ? 0.42 : 0.32, bold: true },
          { text: sublabel, size: live ? 0.26 : 0.22, color: STAGE_DIM },
        ]}
      />
    </group>
  )
}
