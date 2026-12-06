# Contributing

Thanks for improving the Weather Agent. This guide covers setup, the design
rules the codebase follows, and recipes for the changes people usually make.

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) first if you are new to the
project, and [docs/API.md](docs/API.md) for the HTTP contract.

## Prerequisites

| Tool | Version | Why |
|---|---|---|
| Python | 3.14+ | `requires-python` in `pyproject.toml` |
| [uv](https://docs.astral.sh/uv/) | 0.13+ | dependency + environment management |
| [Ollama](https://ollama.com/) | 0.40+ | local model runtime |
| [Redis](https://redis.io/) | 7+ | forecast response cache |
| `qwen3:4b` | — | default model, supports tool calling |

```bash
ollama pull qwen3:4b
ollama list          # confirm the model is present
```

You do **not** need Ollama to run the tests; every provider is faked.

## Setup

```bash
git clone <repo>
cd backend
uv sync                 # creates .venv, installs runtime + dev deps
uv run pytest -q        # should be green before you change anything
```

Run the services:

```bash
uv run weather-api                       # http://localhost:8000/docs
uv run uvicorn backend.api.main:app --reload   # auto-reload while developing
uv run weather-agent "Will it rain in Delhi this week?"
```

## Repository layout

```
src/backend/
├── weather_forecast.py   # Open-Meteo + pandas analysis (data source)
├── qwen_weather_agent.py # CLI built on the shared core
├── agent/                # framework-agnostic core (no FastAPI imports)
│   ├── config.py         # Settings
│   ├── schemas.py        # Pydantic models (domain + tool calls)
│   ├── providers.py      # ports + Open-Meteo/Ollama adapters
│   ├── cache.py          # Redis read-through cache decorator
│   ├── tools.py          # Tool protocol, registry, WeatherTool
│   └── runner.py         # AgentRunner tool loop
└── api/                  # HTTP layer
    ├── schemas.py        # request/response models
    ├── dependencies.py   # DI
    ├── main.py           # create_app(), lifespan, error handlers
    └── routers/          # weather, agent, health
tests/                    # fakes + API/runner tests
docs/                     # API + architecture references
```

**Rule of thumb:** `agent/` must not import `fastapi`, `starlette` or `api/`.
If a change needs HTTP concepts in the core, reconsider the boundary.

## Development workflow

1. Create a branch: `git switch -c feat/short-description`.
2. Make the change with tests.
3. Run `uv run pytest -q`.
4. Exercise the affected endpoint or CLI command.
5. Update docs when the contract or structure changes.
6. Open a PR with a short summary and test evidence.

## Coding standards

- **Type hints everywhere.** Public functions and methods should have complete
  annotations; the codebase is small enough to keep this consistent.
- **Pydantic at the boundaries.** Validate request bodies, query models, tool
  arguments and external payloads with models. Do not hand-roll `if not ...`.
  Use `model_validate()` for third-party data.
- **Async I/O in the API.** Never call `requests`, `time.sleep` or heavy pandas
  work directly from an async path; use `asyncio.to_thread` or an async client.
- **Domain exceptions in the core, HTTP mapping at the edge.** Raise
  `PlaceNotFoundError`, `WeatherUpstreamError`, `LLMError`. Only `api/main.py`
  turns them into status codes.
- **Thin routers.** A router validates input, calls one dependency, and returns
  a model. Orchestration belongs in the service/core layer.
- **Small ports.** Add a method to a protocol only when a consumer needs it.
- **No new dependency without a reason.** Add with `uv add <pkg>`; prefer the
  standard library and existing deps.
- Keep lines around 88 characters and use docstrings for non-obvious modules
  and classes.

## Recipes

### Add a tool

Tools are classes with `name`, `description`, `parameters` and an async
`run(**arguments) -> ToolResult`. The model sees the JSON schema; you get the
arguments back.

```python
# src/backend/agent/tools.py (or a new module next to it)
from pydantic import BaseModel, ConfigDict, ValidationError

from .schemas import ToolResult


class AirQualityArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    location: str


class AirQualityTool:
    name = "get_air_quality"
    description = "Current air quality index for a place."
    parameters = {
        "type": "object",
        "properties": {"location": {"type": "string"}},
        "required": ["location"],
    }

    def __init__(self, service):
        self._service = service

    async def run(self, **arguments) -> ToolResult:
        try:
            args = AirQualityArgs.model_validate(arguments)
        except ValidationError as exc:
            return ToolResult(ok=False, content=f"Error: {exc}")
        reading = await self._service.current(args.location)
        return ToolResult(content=f"AQI in {args.location}: {reading.aqi}")
```

Register it where the object graph is built — both entry points:

```python
# src/backend/api/main.py (lifespan)
ToolRegistry([WeatherTool(weather_provider), AirQualityTool(air_quality_service)])

# src/backend/qwen_weather_agent.py (_ask)
ToolRegistry([WeatherTool(OpenMeteoWeatherProvider()), AirQualityTool(...)])
```

No changes are needed in `AgentRunner`, routers or schemas: this is the
Open/Closed boundary.

### Add or replace an LLM provider

Implement the `LLMProvider` protocol; return a normalised `AssistantMessage`.

```python
from backend.agent.schemas import AssistantMessage


class MyLLMProvider:
    model = "my-model"

    async def chat(self, messages: list[dict], tools: list[dict]) -> AssistantMessage:
        raw = await self._client.post(...)
        return AssistantMessage.model_validate(raw)
```

Wire it in `create_app()` (and the CLI if you want both to use it). The runner
handles tool calls, duplicates and empty-answer retries for you.

### Replace the weather source

Implement `WeatherProvider` and return a validated `WeatherResponse`:

```python
class MyWeatherProvider:
    async def forecast(self, location: str, period: Period) -> WeatherResponse:
        raw = await fetch_something(location, period)
        return WeatherResponse.model_validate(raw)
```

Map "not found" to `PlaceNotFoundError` and upstream failures to
`WeatherUpstreamError`; the API maps those to `404`/`502` automatically.

### Add an endpoint

Create a router module and include it in `create_app()`:

```python
# src/backend/api/routers/time.py
from fastapi import APIRouter

router = APIRouter(tags=["time"])


@router.get("/time")
async def server_time() -> dict[str, str]:
    ...
```

```python
# src/backend/api/main.py
from .routers import agent, health, time, weather

app.include_router(time.router, prefix=settings.api_prefix)
```

If the endpoint returns domain data, add a Pydantic response model in
`api/schemas.py` and set `response_model=...`.

## Testing

```bash
uv run pytest -q          # all tests
uv run pytest tests/test_api.py -q
uv run pytest -k weather  # name filter
```

- `tests/fakes.py` contains `FakeWeatherProvider`, `FakeRunner` and a sample
  `WeatherResponse`.
- `tests/conftest.py` provides `client`, `weather_provider` and `runner`
  fixtures. The `client` fixture already overrides the FastAPI dependencies.
- API tests assert status codes, response shape and that the provider received
  the parsed arguments.
- Runner tests script LLM replies with `ScriptedLLM` and record tool calls.
  Add a case there when you change loop behaviour.

Example:

```python
def test_weather_rejects_bad_period(client):
    response = client.get(
        "/api/v1/weather", params={"location": "Delhi", "period": "year"}
    )
    assert response.status_code == 422
```

Aim for tests that fail for the right reason: assert behaviour, not
implementation details, and keep them independent of the network.

## Debugging

| Symptom | Likely cause / fix |
|---|---|
| `503 Could not reach Ollama` | Start it with `ollama serve`; check `OLLAMA_URL`. |
| `503 Model 'qwen3:4b' is not installed` | `ollama pull qwen3:4b` or set `OLLAMA_MODEL`. |
| `502 Weather data request failed` | Open-Meteo outage. The client makes up to 3 attempts for `429`/`5xx`; try again shortly. |
| `404 No place found` | Refine the name (`"Springfield, Illinois"`), the geocoder uses the best match. |
| First agent request is very slow | The model is loading; later calls are faster. Start Ollama with `OLLAMA_KEEP_ALIVE=30m ollama serve` to keep it warm. |
| Agent answer looks like reasoning | Qwen3 thinking leaked into content. It is stripped at `</think>`; check `strip_reasoning()` if a new template is used. |
| Port already in use | `PORT=8001 uv run weather-api`. |
| Tests cannot import `backend` | Run through `uv run ...` so the editable install is on the path. |

Logs: uvicorn prints one line per request; provider errors include the upstream
status and a truncated body. The CLI prints tool calls to stderr (`->`/`<-`).

## Pull request checklist

- [ ] `uv run pytest -q` passes.
- [ ] New behaviour has a test at the lowest sensible layer.
- [ ] No blocking calls in async code.
- [ ] HTTP status/error mapping still goes through domain exceptions.
- [ ] Public API changes are reflected in `docs/API.md`.
- [ ] Structural/design changes are reflected in `docs/ARCHITECTURE.md`.
- [ ] New env vars are added to `Settings`, `README.md` and the docs.
- [ ] No secrets, tokens or machine-specific paths committed.

## Documentation

| File | Update when |
|---|---|
| `README.md` | Quickstart, commands, env vars change |
| `docs/API.md` | Endpoints, schemas, status codes change |
| `docs/ARCHITECTURE.md` | Modules, flows, patterns or boundaries change |
| `CONTRIBUTING.md` | Setup, standards or workflows change |
