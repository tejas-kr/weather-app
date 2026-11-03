import { formatDay, formatNumber } from '../format'
import type { DayForecast, TimeWindow } from '../types'

interface MetricProps {
  icon: string
  label: string
  value: string
  alert: boolean
  windows?: TimeWindow[]
}

function Metric({ icon, label, value, alert, windows }: MetricProps) {
  return (
    <div className={`metric${alert ? ' metric--alert' : ''}`}>
      <span className="metric__icon" aria-hidden="true">
        {icon}
      </span>
      <dt className="metric__label">{label}</dt>
      <dd className="metric__value">{value}</dd>
      {alert ? <span className="badge">alert</span> : <span />}
      {windows && windows.length > 0 && (
        <span className="metric__windows">
          {windows.slice(0, 3).map((window) => (
            <span className="window" key={`${window.start}-${window.end}`}>
              {window.start}–{window.end}
            </span>
          ))}
          {windows.length > 3 && (
            <span className="window">+{windows.length - 3}</span>
          )}
        </span>
      )}
    </div>
  )
}

export function DayCard({ day, unit }: { day: DayForecast; unit: string }) {
  const alerts =
    day.rain.is_raining ||
    day.high_uv.is_high ||
    day.cloudy.is_cloudy ||
    day.high_wind.is_high

  return (
    <article className={`card day${alerts ? ' day--alert' : ''}`}>
      <header className="day__head">
        <div>
          <span className="day__weekday">{day.weekday}</span>
          <span className="day__date">{formatDay(day.date)}</span>
        </div>
        {alerts && <span className="badge badge--strong">alert</span>}
      </header>

      <div className="day__temps">
        <span className="day__high">
          {formatNumber(day.temp_max)}
          {unit}
        </span>
        <span className="day__low">
          / {formatNumber(day.temp_min)}
          {unit}
        </span>
      </div>

      <dl className="metrics">
        <Metric
          icon="🌧"
          label="Rain"
          value={`${formatNumber(day.rain.total_mm)} mm · ${day.rain.peak_chance_pct}%`}
          alert={day.rain.is_raining}
          windows={day.rain.windows}
        />
        <Metric
          icon="☀"
          label="UV"
          value={formatNumber(day.high_uv.peak_index)}
          alert={day.high_uv.is_high}
          windows={day.high_uv.windows}
        />
        <Metric
          icon="☁"
          label="Cloud"
          value={`${day.cloudy.peak_cover_pct}%`}
          alert={day.cloudy.is_cloudy}
          windows={day.cloudy.windows}
        />
        <Metric
          icon="💨"
          label="Wind"
          value={`${day.high_wind.peak_kmh} km/h · gusts ${day.high_wind.peak_gust_kmh}`}
          alert={day.high_wind.is_high}
          windows={day.high_wind.windows}
        />
      </dl>
    </article>
  )
}
