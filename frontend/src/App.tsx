import { useCallback, useEffect, useState } from 'react'

import { ApiError, getHealth, getWeather } from './api'
import { AgentPanel } from './components/AgentPanel'
import { CurrentCard } from './components/CurrentCard'
import { DayCard } from './components/DayCard'
import { ErrorBanner } from './components/ErrorBanner'
import { SearchBar } from './components/SearchBar'
import type { Period, WeatherResponse } from './types'

const DEFAULT_CITY = 'Delhi'

type BackendState = 'checking' | 'online' | 'offline'

interface UiError {
  message: string
  hint?: string
}

export default function App() {
  const [city, setCity] = useState(DEFAULT_CITY)
  const [period, setPeriod] = useState<Period>('week')
  const [data, setData] = useState<WeatherResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<UiError | null>(null)
  const [backend, setBackend] = useState<BackendState>('checking')

  useEffect(() => {
    let cancelled = false
    getHealth()
      .then(() => {
        if (!cancelled) setBackend('online')
      })
      .catch(() => {
        if (!cancelled) setBackend('offline')
      })
    return () => {
      cancelled = true
    }
  }, [])

  const load = useCallback(async (location: string, nextPeriod: Period) => {
    const trimmed = location.trim()
    if (!trimmed) return

    setBusy(true)
    setError(null)
    try {
      const forecast = await getWeather(trimmed, nextPeriod)
      setData(forecast)
      setBackend('online')
    } catch (err) {
      const apiError = err instanceof ApiError ? err : null
      setError({
        message:
          err instanceof Error ? err.message : 'Could not load the forecast.',
        hint:
          apiError?.status === 0
            ? 'Start the API with: uv run weather-api (port 8000).'
            : apiError?.status === 404
              ? 'Check the place name and try again.'
              : undefined,
      })
      if (apiError?.status === 0) setBackend('offline')
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => {
    void load(DEFAULT_CITY, 'week')
  }, [load])

  function handlePeriodChange(nextPeriod: Period) {
    setPeriod(nextPeriod)
    void load(city, nextPeriod)
  }

  function retry() {
    void load(city, period)
  }

  const statusLabel =
    backend === 'online'
      ? 'API online'
      : backend === 'offline'
        ? 'API offline'
        : 'Checking API'

  const cityName = data?.location.name ?? city

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand__mark" aria-hidden="true">
            <svg
              viewBox="0 0 24 24"
              width="22"
              height="22"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
            >
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
            </svg>
          </span>
          <div>
            <h1>Weather Agent</h1>
            <p>Open-Meteo forecasts, explained by Qwen3</p>
          </div>
        </div>

        <span className={`status status--${backend}`}>
          <span className="status__dot" aria-hidden="true" />
          {statusLabel}
        </span>
      </header>

      {backend === 'offline' && !error && (
        <ErrorBanner
          title="Backend not reachable"
          message="The UI cannot reach the FastAPI server on port 8000."
          hint="Start it with: uv run weather-api"
          onRetry={retry}
        />
      )}

      {error && (
        <ErrorBanner
          title="Forecast unavailable"
          message={error.message}
          hint={error.hint}
          onRetry={retry}
          onDismiss={() => setError(null)}
        />
      )}

      <SearchBar
        city={city}
        period={period}
        busy={busy}
        onCityChange={setCity}
        onPeriodChange={handlePeriodChange}
        onSubmit={() => void load(city, period)}
      />

      <main className="layout">
        <section className="forecast" aria-label="Forecast" aria-busy={busy}>
          {data ? (
            <>
              <CurrentCard data={data} />

              <div className="section-head">
                <div>
                  <h2>Daily forecast</h2>
                  <p className="section-head__note">{thresholdsNote(data)}</p>
                </div>
                <span className="section-head__count">
                  {data.days.length} days
                </span>
              </div>

              <div className="days">
                {data.days.map((day) => (
                  <DayCard key={day.date} day={day} unit={data.current.unit} />
                ))}
              </div>
            </>
          ) : busy ? (
            <>
              <div className="card skeleton skeleton--hero" aria-hidden="true" />
              <div className="days" aria-hidden="true">
                {[0, 1, 2, 3].map((index) => (
                  <div
                    key={index}
                    className="card skeleton skeleton--day"
                  />
                ))}
              </div>
              <p className="sr-only" role="status">
                Loading forecast…
              </p>
            </>
          ) : (
            <div className="card empty">
              <span className="empty__icon" aria-hidden="true">
                ⛅
              </span>
              <h2>Search for a city</h2>
              <p>Current conditions and daily alerts will appear here.</p>
            </div>
          )}
        </section>

        <AgentPanel city={cityName} />
      </main>

      <footer className="footer">
        <span>Data: Open-Meteo</span>
        <span aria-hidden="true">·</span>
        <span>Agent: Qwen3 on Ollama</span>
      </footer>
    </div>
  )
}

function thresholdsNote(data: WeatherResponse): string {
  const { thresholds } = data
  return `Alerts: rain ≥ ${thresholds.rain_chance_pct}% or ${thresholds.rain_mm_per_hour} mm/h · UV ≥ ${thresholds.uv_index} · cloud ≥ ${thresholds.cloud_cover_pct}% · wind ≥ ${thresholds.wind_kmh} km/h`
}
