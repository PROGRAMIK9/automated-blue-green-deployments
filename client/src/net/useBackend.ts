import { useEffect, useReducer } from 'react'
import { initialState, reduce, type AppState } from './reducer'
import type { ServerEvent } from './types'

const FIRST_RETRY_MS = 1000
const MAX_RETRY_MS = 8000

/** Live state from the server's WebSocket. Reconnects with backoff (1 s, 2 s, 4 s, 8 s…). */
export function useBackend(): AppState {
  const [state, dispatch] = useReducer(reduce, initialState)

  useEffect(() => {
    let socket: WebSocket | null = null
    let retryMs = FIRST_RETRY_MS
    let timer: ReturnType<typeof setTimeout> | undefined
    let stopped = false

    const connect = () => {
      const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
      socket = new WebSocket(`${scheme}://${window.location.host}/ws`)
      socket.onopen = () => {
        retryMs = FIRST_RETRY_MS
        dispatch({ type: 'connection', connected: true })
      }
      socket.onmessage = (message) => {
        dispatch(JSON.parse(message.data) as ServerEvent)
      }
      socket.onclose = () => {
        dispatch({ type: 'connection', connected: false })
        if (stopped) return
        timer = setTimeout(connect, retryMs)
        retryMs = Math.min(retryMs * 2, MAX_RETRY_MS)
      }
      socket.onerror = () => socket?.close()
    }

    connect()
    return () => {
      stopped = true
      clearTimeout(timer)
      socket?.close()
    }
  }, [])

  return state
}
