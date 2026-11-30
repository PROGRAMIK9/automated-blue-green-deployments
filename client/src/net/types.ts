// Mirrors server/app/models.py field for field.

export type Slot = 'blue' | 'green'

export type PodPhase = 'pending' | 'starting' | 'ready' | 'crashloop' | 'imagefail' | 'terminating'

export interface PodView {
  name: string
  slot: string
  version: string
  node: string | null
  phase: PodPhase
  restarts: number
}

export interface ServiceView {
  name: string
  slot: string | null
  annotations: Record<string, string>
}

export interface ClusterState {
  reachable: boolean
  pods: PodView[]
  live: ServiceView | null
  preview: ServiceView | null
  replicas: Record<string, number>
}

export interface ScenarioView {
  id: string
  title: string
  description: string
  target_slot: string | null
  version: string | null
  available: boolean
  reason: string | null
  warning: string | null
}

export interface RunView {
  id: string
  scenario_id: string
  title: string
  started_at: number
  finished_at: number | null
  ok: boolean | null
  reason: string | null
}

export interface RequestResult {
  ts: number
  ok: boolean
  status: number | null
  slot: string | null
  version: string | null
  pod: string | null
  latency_ms: number
  error: string | null
}

export interface Stats {
  rps: number
  success_pct: number
  by_slot: Record<string, number>
}

export interface LoadSettings {
  enabled: boolean
  rate: number
}

export type StepKind = 'task' | 'step' | 'reason'

export type ServerEvent =
  | { type: 'snapshot'; cluster: ClusterState; scenarios: ScenarioView[]; run: RunView | null; load: LoadSettings }
  | { type: 'cluster'; cluster: ClusterState }
  | { type: 'scenarios'; items: ScenarioView[] }
  | { type: 'requests'; items: RequestResult[] }
  | { type: 'stats'; stats: Stats }
  | { type: 'run_started'; run: RunView }
  | { type: 'run_log'; line: string }
  | { type: 'run_step'; kind: StepKind; text: string }
  | { type: 'run_finished'; run: RunView }

export const ANN = 'bluegreen.rvce'
