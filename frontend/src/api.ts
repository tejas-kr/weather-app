import type { AgentResponse, Period, WeatherResponse } from './types'

// Empty by default: the Vite dev proxy forwards /api and /health to the
// backend. Set VITE_API_BASE_URL (e.g. http://localhost:8000) for other hosts.
const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json()
    if (body && typeof body === 'object' && 'detail' in body) {
      const detail = (body as { detail: unknown }).detail
      if (typeof detail === 'string') return detail
      if (Array.isArray(detail)) {
        return detail
          .map((item) =>
            item && typeof item === 'object' && 'msg' in item
              ? String((item as { msg: unknown }).msg)
              : JSON.stringify(item),
          )
          .join('; ')
      }
    }
  } catch {
    // The body was not JSON; fall through to the status message.
  }
  return `Request failed with status ${response.status}.`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, init)
  } catch {
    throw new ApiError(0, 'Could not reach the weather API.')
  }

  if (!response.ok) {
    throw new ApiError(response.status, await errorMessage(response))
  }
  return (await response.json()) as T
}

export function getHealth(): Promise<{ status: string }> {
  return request('/health')
}

export function getWeather(
  location: string,
  period: Period,
): Promise<WeatherResponse> {
  const query = new URLSearchParams({ location, period })
  return request(`/api/v1/weather?${query.toString()}`)
}

export function askAgent(question: string): Promise<AgentResponse> {
  return request('/api/v1/agent/ask', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ question }),
  })
}
