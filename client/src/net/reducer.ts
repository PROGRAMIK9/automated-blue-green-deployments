import type {
  ClusterState,
  LoadSettings,
  RequestResult,
  RunView,
  ScenarioView,
  ServerEvent,
  Stats,
  StepKind,
} from './types'

export const MAX_LOG = 500
export const MAX_RECENT = 300
/** Below this success rate (with traffic flowing) the dashboard calls it an outage. */
export const OUTAGE_SUCCESS_PCT = 50

export interface Step {
  kind: StepKind | string
  text: string
}

export interface AppState {
  connected: boolean
  cluster: ClusterState | null
  scenarios: ScenarioView[]
  run: RunView | null
  steps: Step[]
  log: string[]
  stats: Stats | null
  recent: RequestResult[]
  load: LoadSettings
}

export type Action = ServerEvent | { type: 'connection'; connected: boolean }

export const initialState: AppState = {
  connected: false,
  cluster: null,
  scenarios: [],
  run: null,
  steps: [],
  log: [],
  stats: null,
  recent: [],
  load: { enabled: true, rate: 20 },
}

const keepLast = <T,>(items: T[], max: number): T[] => (items.length > max ? items.slice(-max) : items)

export function reduce(state: AppState, action: Action): AppState {
  switch (action.type) {
    case 'connection':
      return { ...state, connected: action.connected }
    case 'snapshot':
      // A (re)connect: trust the server completely, and drop steps from a run we may have missed.
      return {
        ...state,
        cluster: action.cluster,
        scenarios: action.scenarios,
        run: action.run,
        load: action.load,
        steps: [],
        log: [],
      }
    case 'cluster':
      return { ...state, cluster: action.cluster }
    case 'scenarios':
      return { ...state, scenarios: action.items }
    case 'requests':
      return { ...state, recent: keepLast([...state.recent, ...action.items], MAX_RECENT) }
    case 'stats':
      return { ...state, stats: action.stats }
    case 'run_started':
      return { ...state, run: action.run, steps: [], log: [] }
    case 'run_step':
      return { ...state, steps: [...state.steps, { kind: action.kind, text: action.text }] }
    case 'run_log':
      return { ...state, log: keepLast([...state.log, action.line], MAX_LOG) }
    case 'run_finished':
      return { ...state, run: action.run }
    default:
      return state
  }
}

/** Ready pods in a slot. */
export function readyCount(cluster: ClusterState | null, slot: string | null | undefined): number {
  if (!cluster || !slot) return 0
  return cluster.pods.filter((p) => p.slot === slot && p.phase === 'ready').length
}

/**
 * Outage: users are not being served. Either the live slot has no ready pods, or traffic is
 * flowing and fewer than half the requests succeed. A cluster that isn't set up is not an outage.
 */
export function isOutage(state: AppState): boolean {
  const cluster = state.cluster
  if (!cluster || !cluster.reachable || !cluster.live?.slot) return false
  if (readyCount(cluster, cluster.live.slot) === 0) return true
  const stats = state.stats
  return !!stats && stats.rps > 0 && stats.success_pct < OUTAGE_SUCCESS_PCT
}
