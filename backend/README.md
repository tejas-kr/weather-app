# Weather Agent

Local weather service powered by [Open-Meteo](https://open-meteo.com/), with a
Qwen3 model running on [Ollama](https://ollama.com/) that calls it as a tool.
Ships as a CLI, a FastAPI HTTP API, and a React UI.

## Documentation

| Document | Contents |
|---|---|
| [docs/API.md](docs/API.md) | Endpoints, full response schemas, error codes, OpenAPI/client generation |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, request flows, design patterns, concurrency, error model |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Setup, coding standards, recipes for tools/providers/endpoints, test guide |
| [../frontend/README.md](../frontend/README.md) | React UI setup, configuration, and component layout |

## What you get

- Current temperature and feels-like.
- Daily low/high temperature.
- Rain, UV, cloud cover and wind, with hourly windows where they cross
  configurable thresholds.
- `GET /api/v1/weather` for deterministic data.
- `POST /api/v1/agent/ask` for natural-language answers backed by that data.
- A React dashboard for both endpoints (search, daily alerts, agent chat).

## Quickstart

Prerequisites: Python 3.14+, [uv](https://docs.astral.sh/uv/), and Ollama with
tool calling support. Forecasts are cached in Redis; run a local Redis server
(or set `CACHE_ENABLED=0`).

```bash
redis-server                       # or: docker run -p 6379:6379 redis
ollama pull qwen3:4b
uv sync

# HTTP API + interactive docs
uv run weather-api                 # http://localhost:8000/docs

# CLI
uv run weather-agent "Will it rain in Delhi this week?"
```

```bash
# React UI (Node.js 20.19+, in a separate terminal)
cd ../frontend
npm install
npm run dev                        # http://localhost:5173
```

The UI proxies API calls to `http://localhost:8000` during development; see
[../frontend/README.md](../frontend/README.md) for build and deployment options.

```bash
curl "http://localhost:8000/api/v1/weather?location=Delhi&period=day"

curl -X POST http://localhost:8000/api/v1/agent/ask \
  -H 'content-type: application/json' \
  -d '{"question": "Will it rain in Delhi this week?"}'
```

## Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness probe |
| GET | `/api/v1/weather` | Validated forecast (`location`, `period`) |
| POST | `/api/v1/agent/ask` | Agent answers a question (`question`) |
| GET | `/docs` | Swagger UI |
| GET | `/openapi.json` | OpenAPI schema |

`period` is `day` (today), `week` (7 days) or `month` (16 days, the API
maximum).

Errors use `{"detail": ...}`: `422` invalid input, `404` unknown place, `502`
weather upstream unavailable, `503` Ollama unavailable. See
[docs/API.md](docs/API.md) for examples.

## Project layout

```
src/backend/
├── weather_forecast.py     # Open-Meteo fetch + pandas analysis
├── qwen_weather_agent.py   # CLI over the shared agent core
├── agent/                  # framework-agnostic core
│   ├── config.py           # Settings (Pydantic, env-loaded)
│   ├── schemas.py          # domain + tool-call models
│   ├── providers.py        # WeatherProvider / LLMProvider ports + adapters
│   ├── cache.py            # Redis read-through cache decorator
│   ├── tools.py            # Tool protocol, ToolRegistry, WeatherTool
│   └── runner.py           # AgentRunner: the tool-calling loop
└── api/                    # HTTP layer
    ├── schemas.py          # request/response models
    ├── dependencies.py     # DI providers
    ├── main.py             # create_app() factory + error handlers
    └── routers/            # weather, agent, health
tests/                      # API contract + agent-loop tests (no network/model)
docs/                       # API and architecture references
```

The core depends on protocols, not on FastAPI, Ollama or Open-Meteo. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the reasoning and extension
points.

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434` | Ollama endpoint |
| `OLLAMA_MODEL` | `qwen3:4b` | Model used for the agent |
| `QWEN_THINK` | `1` | `0` disables Qwen3 thinking |
| `LLM_TIMEOUT_S` | `900` | Ollama read timeout |
| `LLM_MAX_TOKENS` | `3072` | Per-turn generation cap |
| `LLM_NUM_CTX` | `8192` | Context window |
| `AGENT_MAX_STEPS` | `4` | Max tool-calling turns |
| `CACHE_ENABLED` | `1` | `0` disables the Redis forecast cache |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `CACHE_TTL_S` | `900` | Forecast cache lifetime in seconds |
| `REDIS_TIMEOUT_S` | `1.0` | Redis connect/read timeout; failures fall back to upstream |
| `API_PREFIX` | `/api/v1` | Route prefix |
| `CORS_ORIGINS` | `*` | Comma-separated allowlist |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | `uv run weather-api` bind address |

Settings are defined in `src/backend/agent/config.py` and validated by Pydantic
at startup.

## Tests

```bash
uv run pytest -q
```

Tests override the weather provider and agent runner, so they need neither
network access nor a running model. Fakes live in `tests/fakes.py`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow, standards
and step-by-step recipes (adding tools, providers or endpoints).
