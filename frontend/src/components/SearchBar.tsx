import type { Period } from '../types'

const PERIODS: { value: Period; label: string }[] = [
  { value: 'day', label: 'Today' },
  { value: 'week', label: '7 days' },
  { value: 'month', label: '16 days' },
]

interface SearchBarProps {
  city: string
  period: Period
  busy: boolean
  onCityChange: (value: string) => void
  onPeriodChange: (value: Period) => void
  onSubmit: () => void
}

export function SearchBar({
  city,
  period,
  busy,
  onCityChange,
  onPeriodChange,
  onSubmit,
}: SearchBarProps) {
  return (
    <form
      className="search"
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit()
      }}
    >
      <div className="search__field">
        <label className="sr-only" htmlFor="city">
          City or place
        </label>
        <svg
          className="search__icon"
          viewBox="0 0 24 24"
          width="18"
          height="18"
          aria-hidden="true"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.2-3.2" />
        </svg>
        <input
          id="city"
          value={city}
          disabled={busy}
          placeholder="Search a city, e.g. Delhi"
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => onCityChange(event.target.value)}
        />
      </div>

      <div className="segmented" role="group" aria-label="Forecast period">
        {PERIODS.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={period === option.value}
            disabled={busy}
            onClick={() => onPeriodChange(option.value)}
          >
            {option.label}
          </button>
        ))}
      </div>

      <button
        className="btn btn--primary"
        type="submit"
        disabled={busy || city.trim().length === 0}
      >
        {busy ? 'Loading…' : 'Get forecast'}
      </button>
    </form>
  )
}
