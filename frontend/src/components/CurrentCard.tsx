import { formatLocalTime, formatNumber } from '../format'
import type { WeatherResponse } from '../types'

export function CurrentCard({ data }: { data: WeatherResponse }) {
  const { current, location } = data

  return (
    <section className="card current" aria-label="Current conditions">
      <div className="current__main">
        <p className="current__place">
          {location.name}
          {location.country ? `, ${location.country}` : ''}
        </p>
        <p className="current__meta">
          {location.region ? `${location.region} · ` : ''}
          Local time {formatLocalTime(current.local_time)}
        </p>

        <div className="current__temp">
          <span>{formatNumber(current.temperature)}</span>
          <span className="current__unit">{current.unit}</span>
        </div>
        <p className="current__feels">
          Feels like {formatNumber(current.feels_like)}
          {current.unit}
        </p>
      </div>

      <div className="current__aside">
        <span className="current__coords">
          {location.latitude.toFixed(2)}°, {location.longitude.toFixed(2)}°
        </span>
        <span className="current__source">Open-Meteo</span>
      </div>
    </section>
  )
}
