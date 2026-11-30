import { Billboard, Text } from '@react-three/drei'
import boldFont from '@fontsource/barlow-condensed/files/barlow-condensed-latin-700-normal.woff?url'
import mediumFont from '@fontsource/barlow-condensed/files/barlow-condensed-latin-500-normal.woff?url'
import type { Vec3 } from './layout'

export interface LabelLine {
  text: string
  color?: string
  size?: number // world units; 0.3 ≈ normal label
  bold?: boolean
}

const LINE_GAP = 1.25

/**
 * Text drawn inside the 3D scene (WebGL), always facing the camera.
 * Uses the bundled Barlow Condensed font files, so it works offline. Labels ignore depth
 * (always drawn on top), so floors and platforms never cut through them.
 * (drei's Html labels were tried first: each one mounts its own React root, which
 * misbehaved under React StrictMode and left some labels missing.)
 */
export function Label({ position, lines, anchorX = 'center' }: { position: Vec3; lines: LabelLine[]; anchorX?: 'left' | 'center' }) {
  // Each line starts below the previous one.
  const offsets = lines.map((_, i) => -lines.slice(0, i).reduce((sum, l) => sum + (l.size ?? 0.3) * LINE_GAP, 0))
  return (
    <Billboard position={position}>
      {lines.map((line, i) => {
        const size = line.size ?? 0.3
        const offset = offsets[i]
        return (
          <Text
            key={i}
            position={[0, offset, 0]}
            font={line.bold ? boldFont : mediumFont}
            fontSize={size}
            color={line.color ?? '#dbe4ea'}
            anchorX={anchorX}
            anchorY="top"
            outlineWidth={size * 0.06}
            outlineColor="#17212b"
            renderOrder={10}
          >
            {line.text}
            {/* troika derives its text material from this one, keeping depthTest off */}
            <meshBasicMaterial attach="material" depthTest={false} depthWrite={false} transparent toneMapped={false} />
          </Text>
        )
      })}
    </Billboard>
  )
}
