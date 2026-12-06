# Architecture

This document explains how the service is put together, why the boundaries are
where they are, and where to add code without breaking the design.

## Goals

- Keep weather fetching, prompt/tool orchestration and HTTP concerns separate.
- Let the LLM, the weather source and individual tools be replaceable.
- Never let invalid external data reach the API contract.
- Make the HTTP API testable without a network or a model.
- Share one implementation between the CLI and the HTTP API.

## Layers

```
┌─────────────────────────────────────────────────────────────┐
│ Transport (FastAPI)                                         │
│   api/main.py, api/routers/*, api/schemas.py                │
│   HTTP validation, status codes, CORS, serialization        │
├─────────────────────────────────────────────────────────────┤
│ Composition                                                │
│   api/dependencies.py, create_app() lifespan               │
│   builds providers, tools, runner; owns client lifecycle    │
├─────────────────────────────────────────────────────────────┤
│ Application core (framework-agnostic)                       │
│   agent/runner.py  — tool-calling loop                      │
│   agent/tools.py   — Tool protocol + ToolRegistry           │
├─────────────────────────────────────────────────────────────┤
│ Domain models                                              │
│   agent/schemas.py — Pydantic models, Period, tool calls    │
├─────────────────────────────────────────────────────────────┤
│ Ports & adapters                                           │
│   agent/providers.py                                       │
│   WeatherProvider  ← OpenMeteoWeatherProvider              │
│   LLMProvider      ← OllamaProvider                        │
│   agent/cache.py   — CachingWeatherProvider (Redis)        │
├─────────────────────────────────────────────────────────────┤
│ Data source                                                │
│   weather_forecast.py — Open-Meteo + pandas analysis        │
└─────────────────────────────────────────────────────────────┘
```

Dependencies point **inward**. `agent/runner.py` and `agent/tools.py` know
nothing about FastAPI, httpx, Ollama or Open-Meteo; they only know the ports in
`agent/providers.py` and the models in `agent/schemas.py`.

## Module map

| Module | Responsibility |
|---|---|
| `weather_forecast.py` | Geocode + fetch hourly/daily/current data, compute threshold windows, render CLI report. Also exposes `get_weather()` used by the provider. |
| `agent/config.py` | `Settings` — validated, frozen runtime configuration. |
| `agent/schemas.py` | Weather domain models, tool-call models, `ToolResult`, `AgentResult`. |
| `agent/providers.py` | `WeatherProvider`/`LLMProvider` protocols, adapter implementations, domain exceptions. |
| `agent/cache.py` | `CachingWeatherProvider` decorator and the small Redis cache adapter behind it. |
| `agent/tools.py` | `Tool` protocol, `ToolRegistry`, `WeatherTool`, compact text rendering for the model. |
| `agent/runner.py` | Provider-agnostic tool loop, duplicate-call protection, empty-answer recovery. |
| `api/schemas.py` | Request models (`WeatherQuery`, `AgentRequest`) and response wrappers. |
| `api/dependencies.py` | FastAPI dependency functions and type aliases. |
| `api/routers/*` | One router per concern: `weather`, `agent`, `health`. |
| `api/main.py` | `create_app()` factory, lifespan, error handlers, CORS, console entry point. |
| `qwen_weather_agent.py` | CLI built on the same core (no duplicated logic). |

## Request flows

### `GET /api/v1/weather`

```
client
  → router (WeatherQuery validation)
  → WeatherProviderDep            (from app.state)
  → CachingWeatherProvider.forecast()   (when CACHE_ENABLED)
      → Redis GET (hit → validate → return)
      → OpenMeteoWeatherProvider.forecast()
      → asyncio.to_thread(get_weather)   (requests + pandas off the event loop)
      → WeatherResponse.model_validate() (contract enforcement)
      → Redis SET (TTL from CACHE_TTL_S)
  → JSON response
```

Cache lookups are keyed by normalised location + period and versioned
(`weather:v1:...`). A Redis outage, timeout or malformed entry is logged and
treated as a miss, so requests still work without the cache.

Any failure becomes a domain exception (`PlaceNotFoundError`,
`WeatherUpstreamError`) and is converted to `404`/`502` by the app-level
exception handlers. Routers contain no error-mapping logic.

### `POST /api/v1/agent/ask`

```
client
  → router (AgentRequest validation)
  → AgentRunnerDep
  → AgentRunner.ask(question)
      loop (max AGENT_MAX_STEPS):
        OllamaProvider.chat(messages, tool_schemas)
        if tool_calls:
          ToolRegistry.get(name)
          Tool.run(**arguments)        # WeatherTool → WeatherProvider
          append tool result to messages
        else:
          return answer
  → AgentResponse(model, answer, tool_calls)
```

The model sees a **compact text** version of the forecast, not the full JSON.
`compact_weather()` keeps prompt size (and therefore latency) down for a 4B
model. The full structured data is still available to HTTP clients through
`GET /weather`.

## Design patterns

| Pattern | Where | Why |
|---|---|---|
| Ports & adapters | `agent/providers.py` | Swap Open-Meteo/Ollama without touching business code. |
| Strategy | `LLMProvider`, `WeatherProvider`, `Tool` | Interchangeable implementations behind a protocol. |
| Registry | `ToolRegistry` | Add tools by registration; runner/routers unchanged. |
| Factory | `create_app(settings)` | One place to assemble the object graph. |
| Composition root | lifespan in `api/main.py` | Owns singleton clients and shutdown. |
| Adapter (sync → async) | `OpenMeteoWeatherProvider` | Uses `asyncio.to_thread` for blocking pandas/requests code. |
| Decorator | `CachingWeatherProvider` | Adds caching around the weather port without changing callers. |
| Dependency injection | `Depends` + `app.state` | Tests override providers without monkeypatching. |
| DTO / contract | Pydantic models in `agent/schemas.py` | Validate upstream data and tool arguments at the boundary. |

### SOLID mapping

- **S** — routers do HTTP, `AgentRunner` orchestrates, providers transport,
  `WeatherTool` adapts a forecast to a model tool.
- **O** — new tools are new classes registered in `ToolRegistry`; no existing
  branch needs editing.
- **L** — adapters satisfy the protocols; the runner treats any `LLMProvider`
  identically.
- **I** — ports are small: weather has one method; the LLM has `chat`.
- **D** — high-level code depends on protocols, not concrete clients. Concrete
  wiring happens in the composition root.

## Concurrency and performance

- One `httpx.AsyncClient` is created per application lifespan and reused for
  every Ollama call. Do not create clients per request.
- The weather stack (`requests` + pandas) is synchronous. It is always called
  through `asyncio.to_thread` so it cannot block the event loop.
- Tool schemas are built once in `ToolRegistry.__init__` and reused.
- The agent loop is bounded by `AGENT_MAX_STEPS`; duplicate tool calls with
  identical arguments are short-circuited to avoid loops.
- Ollama serialises generation internally, so concurrent agent requests queue
  at the model. Add a semaphore/queue if you need explicit backpressure.
- Forecasts are cached in Redis behind the `WeatherProvider` port (decorator
  around the adapter), never inside routers. Keys are normalised and versioned,
  and the TTL is configurable with `CACHE_TTL_S`.
- Redis is optional at runtime: cache reads/writes fail open to the upstream
  call using a short `REDIS_TIMEOUT_S`, so an unavailable cache cannot take the
  API down.

## Error model

| Domain exception | HTTP | Raised by |
|---|---|---|
| `PlaceNotFoundError` | 404 | `OpenMeteoWeatherProvider` when `get_weather` returns `No place found` |
| `WeatherUpstreamError` | 502 | Upstream failure or invalid payload |
| `LLMError` | 503 | Ollama transport/model errors |
| `ValidationError` | 422 | Pydantic at the HTTP or tool boundary |

Tool-level failures never raise out of the agent loop. `ToolResult.ok=False`
and the error text are fed back to the model, which can explain the problem.

## Testing strategy

- **API contract tests** (`tests/test_api.py`) use `TestClient` and override
  `get_weather_provider` / `get_agent_runner`. No network, no model.
- **Agent loop tests** (`tests/test_agent_runner.py`) script the LLM replies and
  use a recording tool. They cover tool execution, duplicate suppression,
  unknown tools, tool exceptions, empty answers and max-step fallback.
- Fakes live in `tests/fakes.py`; fixtures in `tests/conftest.py`.

When adding behaviour, prefer a unit test at the lowest layer that can express
it. Only add an API test when the HTTP contract changes.

## Known limitations / next steps

- No authentication or rate limiting; intended for local/trusted use.
- No streaming (`/agent/ask` returns once the model finishes).
- Forecast/geocoding responses are cached; errors and `no place found` results
  are not cached.
- `month` means 16 days, the Open-Meteo hourly limit.
- One Ollama model and one weather source are wired by default; both are
  replaceable through the ports.
- The pandas/report code in `weather_forecast.py` could be split into
  "fetch" and "analyse" modules if it grows further.
