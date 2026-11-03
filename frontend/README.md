# Weather Agent UI

A small React + TypeScript interface for the FastAPI weather backend. It shows
current conditions and daily forecasts from Open-Meteo, highlights alert
thresholds (rain, UV, cloud, wind), and lets you ask the local Qwen3 agent a
weather question.

## Requirements

- Node.js **20.19+** (or 22.12+), npm
- The backend API running at `http://localhost:8000`

## Quick start (whole stack)

From the `weather-app` directory:

```bash
./start.sh
```

The script checks the prerequisites, runs `uv sync` and `npm install`, starts the
backend and UI together, and stops both on Ctrl+C. It prints the Ollama setup
steps first; run `ollama pull qwen3:4b` before using the agent.

## Run locally

```bash
# terminal 1 - backend
cd ../backend
uv run weather-api

# terminal 2 - UI
npm install
npm run dev
```

Open <http://localhost:5173>.

The Vite dev server proxies `/api` and `/health` to `http://localhost:8000`, so
there is no extra CORS or base-URL configuration in development.

## Configuration

| Variable            | Default | Purpose                                            |
| ------------------- | ------- | -------------------------------------------------- |
| `VITE_API_BASE_URL` | `""`    | API origin, e.g. `http://localhost:8000` for a build |

For a deployed build, create `.env.local`:

```bash
VITE_API_BASE_URL=http://localhost:8000
```

The backend enables CORS for all origins, so this works without proxy changes.
Then build and preview:

```bash
npm run build
npm run preview
```

## Features

- Search any city/place and switch between **Today**, **7 days**, and **16 days**.
- Current temperature, feels-like, local time, and coordinates.
- Per-day high/low plus measured values for rain, UV, cloud cover, and wind.
- Alert badges and time windows for each threshold.
- Agent panel with sample questions, a live elapsed timer, the model answer,
  and the tools the agent called.
- Backend health indicator, loading skeletons, and inline error recovery.

## Notes

- The agent endpoint runs a local tool-calling loop. On a 4 GB GPU with
  `qwen3:4b`, a request can take from ~20 seconds (one day) to several minutes
  (a full week). The UI shows a timer while it waits; it does not time out.
- Forecast data comes from [Open-Meteo](https://open-meteo.com/); the agent runs
  through [Ollama](https://ollama.com/).
- This is a UI-only package; it doesn't duplicate any backend validation. The
  API response is modelled in `src/types.ts` and mirrors the Pydantic schemas.

## Project layout

```text
src/
  api.ts               fetch wrapper + typed API calls
  types.ts             API response types (mirrors backend schemas)
  format.ts            number/date formatting helpers
  App.tsx              page state, search, forecast loading
  components/
    SearchBar.tsx      city input + period switcher
    CurrentCard.tsx    current conditions panel
    DayCard.tsx        one day of forecast + threshold metrics
    AgentPanel.tsx     agent question form, timer, answer, tool calls
    ErrorBanner.tsx    dismissible/retryable error message
  styles.css           dark, responsive theme
```
