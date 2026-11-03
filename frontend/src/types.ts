// Mirrors the Pydantic models in src/backend/agent/schemas.py.

export type Period = 'day' | 'week' | 'month'

export interface TimeWindow {
  start: string
  end: string
}

export interface RainWindow extends TimeWindow {
  max_mm: number
  peak_chance_pct: number
}

export interface UvWindow extends TimeWindow {
  peak_index: number
}

export interface CloudWindow extends TimeWindow {
  peak_cover_pct: number
}

export interface WindWindow extends TimeWindow {
  peak_kmh: number
  peak_gust_kmh: number
}

export interface RainInfo {
  is_raining: boolean
  peak_chance_pct: number
  total_mm: number
  windows?: RainWindow[]
}

export interface UvInfo {
  is_high: boolean
  peak_index: number
  windows?: UvWindow[]
}

export interface CloudInfo {
  is_cloudy: boolean
  peak_cover_pct: number
  windows?: CloudWindow[]
}

export interface WindInfo {
  is_high: boolean
  peak_kmh: number
  peak_gust_kmh: number
  windows?: WindWindow[]
}

export interface DayForecast {
  date: string
  weekday: string
  temp_min: number
  temp_max: number
  rain: RainInfo
  high_uv: UvInfo
  cloudy: CloudInfo
  high_wind: WindInfo
  summary: string
}

export interface Location {
  name: string
  region: string | null
  country: string | null
  latitude: number
  longitude: number
}

export interface CurrentConditions {
  local_time: string
  temperature: number | null
  feels_like: number | null
  unit: string
}

export interface Thresholds {
  rain_chance_pct: number
  rain_mm_per_hour: number
  uv_index: number
  cloud_cover_pct: number
  wind_kmh: number
}

export interface WeatherResponse {
  location: Location
  current: CurrentConditions
  thresholds: Thresholds
  days: DayForecast[]
}

export interface ToolCallRecord {
  name: string
  arguments: Record<string, unknown>
  ok: boolean
}

export interface AgentResponse {
  model: string
  answer: string
  tool_calls: ToolCallRecord[]
}
