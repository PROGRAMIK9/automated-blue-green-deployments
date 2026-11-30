import { useEffect, useRef, useState } from 'react'
import type { Step } from '../net/reducer'
import type { RunView } from '../net/types'
import { PANEL_HEADING } from './ScenarioPanel'

interface Props {
  run: RunView | null
  steps: Step[]
  log: string[]
}

const STATUS: Record<string, string> = {
  running: 'text-signal-ink',
  ok: 'text-slot-green-ink',
  failed: 'text-fail-ink',
}

// A lamp on the track line for each step. The line is drawn inside the list's own padding,
// so the scrolling list doesn't clip the lamps.
const DOT =
  "before:absolute before:top-[7px] before:-left-[21px] before:size-2.5 before:rounded-full before:border-2 before:content-['']"
const TRACK =
  'bg-[linear-gradient(var(--color-ink),var(--color-ink))] bg-[length:2px_100%] bg-[position:8px_0] bg-no-repeat'


/** Current time in seconds, ticking once a second (keeps "Running for N s" live). */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => clearInterval(timer)
  }, [])
  return now
}

function status(run: RunView, now: number): { label: string; kind: string } {
  const end = run.finished_at ?? now
  const secs = `${Math.max(0, Math.round(end - run.started_at))} s`
  if (run.finished_at === null) return { label: `Running for ${secs}`, kind: 'running' }
  if (run.ok) return { label: `Succeeded in ${secs}`, kind: 'ok' }
  return { label: `Failed after ${secs}`, kind: 'failed' }
}

export function RunLog({ run, steps, log }: Props) {
  const listRef = useRef<HTMLOListElement>(null)
  const now = useNow()

  useEffect(() => {
    const list = listRef.current
    if (list) list.scrollTop = list.scrollHeight
  }, [steps.length])

  const heading = (
    <h2 id="runlog-heading" className={PANEL_HEADING}>
      Ansible
    </h2>
  )

  if (!run) {
    return (
      <section aria-labelledby="runlog-heading">
        {heading}
        <p className="text-step--1 text-ink-soft">
          Pick a scenario. Each step Ansible takes will appear here as it happens.
        </p>
      </section>
    )
  }

  const { label, kind } = status(run, now)
  const visible = steps.filter((s) => s.kind !== 'task')
  const last = visible.length - 1

  return (
    <section aria-labelledby="runlog-heading">
      {heading}
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="font-cond text-step-1 font-semibold">{run.title}</span>
        <span className={`text-step--1 font-semibold ${STATUS[kind]}`}>{label}</span>
      </div>
      <ol ref={listRef} aria-live="polite" className={`relative max-h-64 overflow-y-auto pl-6 ${TRACK}`}>
        {visible.map((step, i) =>
          step.kind === 'reason' ? (
            <li
              key={i}
              className={`relative my-1 border-l-4 border-fail bg-fail-wash px-2.5 py-2 text-step--1 leading-snug text-fail-ink ${DOT} before:top-3 before:-left-[25px] before:border-fail-ink before:bg-fail`}
            >
              <strong>Stopped: </strong>
              {step.text}
            </li>
          ) : (
            <li
              key={i}
              className={`relative pt-[3px] pb-[5px] text-step--1 leading-snug ${DOT} ${
                kind === 'running' && i === last
                  ? 'before:border-signal-ink before:bg-signal before:shadow-[0_0_8px_var(--color-signal)]'
                  : 'before:border-ink before:bg-enamel'
              }`}
            >
              {step.text}
            </li>
          ),
        )}
        {visible.length === 0 && (
          <li className="py-1 text-step--1 text-ink-soft">
            {kind === 'running' && now - run.started_at > 3
              ? 'This page opened partway through the run. New steps will appear here as they happen.'
              : kind === 'running'
                ? 'Starting Ansible…'
                : 'This run finished before the page opened.'}
          </li>
        )}
      </ol>
      <details className="mt-2.5 text-step--1">
        <summary className="cursor-pointer text-ink-soft">Show raw Ansible output ({log.length} lines)</summary>
        <pre className="mt-2 max-h-60 overflow-auto rounded-panel bg-stage p-2.5 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap text-stage-ink">
          {log.join('\n')}
        </pre>
      </details>
    </section>
  )
}
