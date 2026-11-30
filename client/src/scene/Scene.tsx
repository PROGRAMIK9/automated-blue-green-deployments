import { OrbitControls } from '@react-three/drei'
import { Canvas, useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import type { MeshBasicMaterial } from 'three'
import type { ClusterState, RequestResult } from '../net/types'
import { ANN } from '../net/types'
import { PLATFORM, slotColor, STAGE, STAGE_DIM, TRACK, ZONE } from './colors'
import { Gateway } from './Gateway'
import { Label } from './Label'
import {
  layoutPods,
  LIVE_GATEWAY_POS,
  nodePlatforms,
  PLATFORM_HALF_WIDTH,
  PREVIEW_GATEWAY_POS,
  slotZoneCenter,
  USERS_POS,
  type SlotName,
} from './layout'
import { Particles } from './Particles'
import { PodBlock } from './PodBlock'

const ZONE_SIZE: [number, number] = [9.2, 4.6]
const asSlot = (slot: string | null | undefined): SlotName | null =>
  slot === 'blue' || slot === 'green' ? slot : null

/** A slot zone: a dark pad, glowing in its colour while it carries traffic. */
function Zone({ slot, live, version }: { slot: SlotName; live: boolean; version: string }) {
  const glow = useRef<MeshBasicMaterial>(null)
  const [x, , z] = slotZoneCenter(slot)
  useFrame((state, dt) => {
    if (!glow.current) return
    const target = live ? 0.16 + 0.05 * Math.sin(state.clock.elapsedTime * 2) : 0
    glow.current.opacity += (target - glow.current.opacity) * (1 - Math.exp(-dt * 4))
  })
  return (
    <group position={[x, 0, z]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={ZONE_SIZE} />
        <meshStandardMaterial color={ZONE} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]}>
        <planeGeometry args={ZONE_SIZE} />
        <meshBasicMaterial ref={glow} color={slotColor(slot)} transparent opacity={0} toneMapped={false} />
      </mesh>
      <Label
        position={[-ZONE_SIZE[0] / 2 + 0.2, 0.2, -ZONE_SIZE[1] / 2 + 0.1]}
        anchorX="left"
        lines={[
          { text: `${slot === 'blue' ? 'Blue' : 'Green'} slot`, size: 0.48, bold: true, color: slotColor(slot) },
          { text: `${version ? `${version}, ` : ''}${live ? 'live' : 'standby'}`, size: 0.3, color: STAGE_DIM },
        ]}
      />
    </group>
  )
}

function Users() {
  const dots: [number, number, number][] = [
    [0, 0, 0], [0.45, 0, 0.35], [-0.4, 0, 0.3], [0.3, 0, -0.42], [-0.35, 0, -0.35],
  ]
  return (
    <group position={USERS_POS}>
      {dots.map((d, i) => (
        <mesh key={i} position={d}>
          <sphereGeometry args={[0.17, 16, 16]} />
          <meshStandardMaterial color="#c9d4dc" />
        </mesh>
      ))}
      <Label
        position={[0, -0.3, 1.1]}
        lines={[
          { text: 'Users', size: 0.42, bold: true },
          { text: 'test traffic from the server', size: 0.26, color: STAGE_DIM },
        ]}
      />
    </group>
  )
}

/** The track from Users to the live gateway. */
function Track() {
  const length = LIVE_GATEWAY_POS[0] - USERS_POS[0]
  return (
    <mesh position={[(USERS_POS[0] + LIVE_GATEWAY_POS[0]) / 2, USERS_POS[1], 0]} rotation={[0, 0, Math.PI / 2]}>
      <cylinderGeometry args={[0.05, 0.05, length, 8]} />
      <meshBasicMaterial color={TRACK} />
    </mesh>
  )
}

export function Scene({ cluster, recent }: { cluster: ClusterState; recent: RequestResult[] }) {
  const positions = useMemo(() => layoutPods(cluster.pods), [cluster.pods])
  const platforms = useMemo(() => nodePlatforms(cluster.pods), [cluster.pods])
  const liveSlot = asSlot(cluster.live?.slot)
  const previewSlot = asSlot(cluster.preview?.slot)
  const liveVersion = cluster.live?.annotations[`${ANN}/live-version`] ?? ''
  const versionOf = (slot: SlotName) =>
    slot === liveSlot ? liveVersion : (cluster.pods.find((p) => p.slot === slot && p.phase !== 'terminating')?.version ?? '')

  return (
    <Canvas camera={{ position: [0, 15, 15.5], fov: 40 }} dpr={[1, 2]} className="!absolute inset-0">
      <color attach="background" args={[STAGE]} />
      <ambientLight intensity={0.7} />
      <directionalLight position={[5, 10, 6]} intensity={1.6} />

      <Users />
      <Track />
      <Gateway position={LIVE_GATEWAY_POS} slot={liveSlot} label="app-live" sublabel="port 30080, real traffic" live />
      <Gateway position={PREVIEW_GATEWAY_POS} slot={previewSlot} label="app-preview" sublabel="port 30081, smoke tests" live={false} />

      {(['blue', 'green'] as const).map((slot) => (
        <Zone key={slot} slot={slot} live={slot === liveSlot} version={versionOf(slot)} />
      ))}

      {platforms.map((p) => (
        <group key={`${p.slot}-${p.node}`} position={p.pos}>
          <mesh position={[0, 0.05, 0]}>
            <boxGeometry args={[PLATFORM_HALF_WIDTH * 2, 0.1, PLATFORM_HALF_WIDTH * 2]} />
            <meshStandardMaterial color={PLATFORM} />
          </mesh>
          <Label
            position={[0, 0.15, PLATFORM_HALF_WIDTH + 0.35]}
            lines={[{ text: p.node.replace(/^bluegreen-/, ''), size: 0.32, color: STAGE_DIM }]}
          />
        </group>
      ))}

      {cluster.pods.map((pod) => {
        const target = positions.get(pod.name)
        return target ? <PodBlock key={pod.name} pod={pod} target={target} /> : null
      })}

      <Particles recent={recent} positions={positions} />

      <OrbitControls
        target={[0, 0, 0.6]}
        enablePan={false}
        enableDamping
        minDistance={9}
        maxDistance={30}
        maxPolarAngle={1.25}
      />
    </Canvas>
  )
}
