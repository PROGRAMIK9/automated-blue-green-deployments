// Same values as the Tailwind theme in src/index.css.
export const SLOT_COLOR = { blue: '#3b82f6', green: '#22c55e' } as const
export const FAIL = '#ef4444'
export const SIGNAL = '#f2a900'
export const STAGE = '#17212b'
export const STAGE_DIM = '#9fb0bb'
export const ZONE = '#1f2c38'
export const PLATFORM = '#2a3a48'
export const TRACK = '#4a5c6b'
export const IDLE = '#6b7785'

export const slotColor = (slot: string | null | undefined): string =>
  slot === 'blue' || slot === 'green' ? SLOT_COLOR[slot] : IDLE
