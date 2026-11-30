// REST calls to the control-panel server (proxied by Vite to 127.0.0.1:8000).

async function post(path: string, body?: unknown): Promise<void> {
  const response = await fetch(path, {
    method: 'POST',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const data = await response.json()
      if (typeof data?.detail === 'string') detail = data.detail
    } catch {
      // keep the status text
    }
    throw new Error(detail)
  }
}

export function runScenario(id: string): Promise<void> {
  return post(`/api/scenarios/${encodeURIComponent(id)}/run`)
}

export function setLoad(enabled: boolean, rate: number): Promise<void> {
  return post('/api/load', { enabled, rate })
}
