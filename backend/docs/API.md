# API Reference

The service exposes a JSON HTTP API for two jobs:

1. **Forecast data** — validated current conditions plus per-day min/max
   temperature, rain, UV, cloud cover and wind.
2. **Agent answers** — a local Qwen model that calls the forecast tool and
   explains the result in natural language.

| | |
|---|---|
| Base URL | `http://localhost:8000` |
| API prefix | `/api/v1` (configurable with `API_PREFIX`) |
| Content type | `application/json` |
| Interactive docs | [`/docs`](http://localhost:8000/docs) (Swagger UI) |
| OpenAPI schema | [`/openapi.json`](http://localhost:8000/openapi.json) |

The OpenAPI schema is the source of truth. This document explains the parts you
cannot infer from the schema: semantics, status codes and operational limits.

## Conventions

- Request and response bodies use `snake_case`.
- Unknown fields are rejected with `422` (query params and JSON bodies both use
  `extra="forbid"`).
- Errors always use the shape `{"detail": ...}`. Validation errors use
  FastAPI's list form, domain errors use a string.
- All temperatures are Celsius and wind speeds km/h unless stated otherwise.
  Units are included in the response (`current.unit`) so clients do not have to
  hard-code them.

---

## `POST /api/v1/agent/ask`

Runs the tool-calling loop: the model decides to call `get_weather`, the server
executes it against Open-Meteo, feeds the measurements back, and returns the
model's answer.

### Request body

| Field | Type | Rules |
|---|---|---|
| `question` | string | required, 3–1000 characters, whitespace-trimmed |

```bash
curl -X POST http://localhost:8000/api/v1/agent/ask \
  -H 'content-type: application/json' \
  -d '{"question": "Will it rain in Delhi this week?"}'
```

### Response `200`

| Field | Type | Description |
|---|---|---|
| `model` | string | Ollama model that produced the answer |
| `answer` | string | Final natural-language answer |
| `tool_calls` | array | Tools the model invoked, in order |
| `tool_calls[].name` | string | Tool name (currently always `get_weather`) |
| `tool_calls[].arguments` | object | Arguments the model passed |
| `tool_calls[].ok` | boolean | `false` when the tool reported an error |

```json
{
  "model": "qwen3:4b",
  "answer": "Current temperature in Delhi is 23.7°C (feels like 24.9°C). It is not cloudy (0% cloud cover).",
  "tool_calls": [
    {
      "name": "get_weather",
      "arguments": { "location": "Delhi", "period": "day" },
      "ok": true
    }
  ]
}
```

### Behaviour and limits

- The model chooses the period itself. `next 3 days` generally maps to the
  7-day forecast; ask for a specific horizon if you need one.
- **This endpoint is slow.** A small model on CPU can take 30 s to several
  minutes. Set client timeouts above `LLM_TIMEOUT_S` (default 900 s).
- No streaming yet. The response is returned once the loop finishes.
- `AGENT_MAX_STEPS` (default 4) bounds tool-calling turns. If the model never
  answers, `answer` starts with `Stopped:`.
- Tool failures are fed back to the model as text, so the model can explain
  them. Only Ollama/transport failures surface as `503`.

---

## `GET /api/v1/weather`

Returns the validated forecast data with no model involved. Fast and
deterministic.

### Query parameters

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `location` | string | — | required, 1–120 characters, best match from the geocoder |
| `period` | enum | `week` | `day` (today), `week` (7 days), `month` (16 days, API maximum) |

```bash
curl "http://localhost:8000/api/v1/weather?location=Delhi&period=week"
```

### Response `200`

```json
{
  "location": {
    "name": "Berlin",
    "region": "State of Berlin",
    "country": "Germany",
    "latitude": 52.52437,
    "longitude": 13.41053
  },
  "current": {
    "local_time": "2026-11-03 14:30",
    "temperature": 9.7,
    "feels_like": 6.4,
    "unit": "°C"
  },
  "thresholds": {
    "rain_chance_pct": 50,
    "rain_mm_per_hour": 0.2,
    "uv_index": 6,
    "cloud_cover_pct": 70,
    "wind_kmh": 30
  },
  "days": [
    {
      "date": "2026-11-03",
      "weekday": "Tue",
      "temp_min": 3.8,
      "temp_max": 9.8,
      "rain": { "is_raining": false, "peak_chance_pct": 10, "total_mm": 0.0 },
      "high_uv": { "is_high": false, "peak_index": 1.9 },
      "cloudy": {
        "is_cloudy": true,
        "peak_cover_pct": 100,
        "windows": [
          { "start": "00:00", "end": "06:00", "peak_cover_pct": 100 },
          { "start": "23:00", "end": "24:00", "peak_cover_pct": 96 }
        ]
      },
      "high_wind": { "is_high": false, "peak_kmh": 11, "peak_gust_kmh": 25 },
      "summary": "Tue 03 Nov: low 3.8°C / high 9.8°C; rain 0.0 mm (peak 10%); UV 1.9; cloud 100%; wind 11 km/h (gusts 25) | thresholds hit: CLOUDY"
    }
  ]
}
```

Only two `cloudy.windows` entries are shown; the real payload includes all of
them. The example is trimmed to one of the seven days.

### Schema reference

#### `WeatherResponse`

| Field | Type | Description |
|---|---|---|
| `location` | object | Resolved place |
| `current` | object | Conditions at request time |
| `thresholds` | object | Alert thresholds used for the `is_*` flags |
| `days` | array of `DayForecast` | One entry per forecast day |

#### `Location`

| Field | Type | Description |
|---|---|---|
| `name` | string | Place name |
| `region` | string \| null | State/province when available |
| `country` | string \| null | Country |
| `latitude`, `longitude` | number | Coordinates used for the forecast |

#### `CurrentConditions`

| Field | Type | Description |
|---|---|---|
| `local_time` | string | Local time at the place, `YYYY-MM-DD HH:MM` |
| `temperature` | number \| null | Current temperature |
| `feels_like` | number \| null | Apparent temperature |
| `unit` | string | Temperature unit, normally `°C` |

#### `DayForecast`

| Field | Type | Description |
|---|---|---|
| `date` | `YYYY-MM-DD` | Forecast date |
| `weekday` | string | Short weekday (`Mon`…`Sun`) |
| `temp_min`, `temp_max` | number | Daily low/high |
| `rain` | `RainInfo` | Rain summary |
| `high_uv` | `UvInfo` | UV summary |
| `cloudy` | `CloudInfo` | Cloud summary |
| `high_wind` | `WindInfo` | Wind summary |
| `summary` | string | Pre-rendered one-line summary |

#### Conditions

| Object | Fields |
|---|---|
| `RainInfo` | `is_raining: bool`, `peak_chance_pct: int`, `total_mm: float`, `windows: RainWindow[]` |
| `UvInfo` | `is_high: bool`, `peak_index: float`, `windows: UvWindow[]` |
| `CloudInfo` | `is_cloudy: bool`, `peak_cover_pct: int`, `windows: CloudWindow[]` |
| `WindInfo` | `is_high: bool`, `peak_kmh: int`, `peak_gust_kmh: int`, `windows: WindWindow[]` |

`is_*` is `true` when at least one hour crossed the matching entry in
`thresholds`. The peaks are always real measured values, including when the
flag is `false`.

#### Windows

A window is a run of consecutive hours over a threshold.

| Object | Extra fields |
|---|---|
| `RainWindow` | `start`, `end`, `max_mm`, `peak_chance_pct` |
| `UvWindow` | `start`, `end`, `peak_index` |
| `CloudWindow` | `start`, `end`, `peak_cover_pct` |
| `WindWindow` | `start`, `end`, `peak_kmh`, `peak_gust_kmh` |

- `start` is inclusive, `end` is exclusive.
- A window ending at midnight is rendered as `"24:00"`, not `"00:00"`.
- `windows` is **omitted** when there are no qualifying hours; treat a missing
  key as an empty list (the Pydantic models default to `[]`).

---

## `GET /health`

Liveness probe. Does not call Open-Meteo or Ollama.

```json
{ "status": "ok" }
```

---

## Errors

| Status | When | Body |
|---|---|---|
| `404` | Geocoder found no place | `{"detail": "No place found for 'Atlantis'"}` |
| `422` | Invalid query/body (bad enum, blank string, unknown field) | FastAPI validation list |
| `502` | Open-Meteo unavailable or returned unusable data | `{"detail": "Weather data request failed: ..."}` |
| `503` | Ollama unreachable, model missing, or LLM error | `{"detail": "Could not reach Ollama at ..."}` |
| `500` | Unexpected server error | FastAPI default |

Validation example:

```json
{
  "detail": [
    {
      "type": "enum",
      "loc": ["query", "period"],
      "msg": "Input should be 'day', 'week' or 'month'",
      "input": "year"
    }
  ]
}
```

Unknown query parameters and unknown JSON body fields are rejected on purpose;
send only documented fields.

---

## OpenAPI and clients

```bash
curl http://localhost:8000/openapi.json > openapi.json
```

You can generate typed clients from it, for example:

```bash
npx openapi-typescript openapi.json -o src/api-types.ts
# or
uvx openapi-python-client generate --path openapi.json
```

Because the schema is generated from the same Pydantic models used at runtime,
generated clients stay in sync with the implementation.

## Upstream services

| Upstream | Used for | Notes |
|---|---|---|
| [Open-Meteo](https://open-meteo.com/) | Geocoding and forecast | Free, no key. Requests retry transient `429`/`5xx` up to 3 attempts. |
| [Ollama](http://localhost:11434) | Qwen3 chat + tool calls | Must be running locally with the configured model pulled. |
| [Redis](https://redis.io/) | Forecast response cache | Optional at runtime; failures fall back to Open-Meteo. Configure with `REDIS_URL`, `CACHE_TTL_S` and `CACHE_ENABLED`. |
