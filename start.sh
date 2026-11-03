#!/usr/bin/env bash
#
# Start the whole Weather Agent stack:
#   - FastAPI backend (Open-Meteo + Qwen tool loop)
#   - Vite/React frontend
#
# Usage (from anywhere):
#   ./start.sh
#
set -Eeuo pipefail

ROOT_DIR="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

cat <<'EOF'
╔══════════════════════════════════════════════════════════════╗
║  BEFORE YOU START                                            ║
║                                                              ║
║  1. Install Ollama:  https://ollama.com/download             ║
║  2. Pull the model:   ollama pull qwen3:4b                   ║
║  3. Keep Ollama running (ollama serve if needed)             ║
║                                                              ║
║  The forecast still works without Ollama, but the agent      ║
║  endpoint needs both Ollama and qwen3:4b.                    ║
╚══════════════════════════════════════════════════════════════╝
EOF

# ---------------------------------------------------------------- preflight

if ! command -v uv >/dev/null 2>&1; then
  cat >&2 <<'EOF'
ERROR: uv is required but was not found on PATH.
Install it with:
  curl -LsSf https://astral.sh/uv/install.sh | sh
EOF
  exit 1
fi

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  cat >&2 <<'EOF'
ERROR: Node.js and npm are required but were not found on PATH.
Install Node.js 20.19+ or 22.12+ from:
  https://nodejs.org/
EOF
  exit 1
fi

NODE_VERSION="$(node -p 'process.versions.node')"
if ! node -e '
  const [major, minor] = process.versions.node.split(".").map(Number);
  process.exit((major === 20 && minor >= 19) || (major === 22 && minor >= 12) || major > 22 ? 0 : 1);
'; then
  echo "ERROR: Node.js $NODE_VERSION is too old. Install Node.js 20.19+ or 22.12+." >&2
  exit 1
fi

if ! command -v ollama >/dev/null 2>&1; then
  echo "WARNING: Ollama is not installed. The agent endpoint will not work."
  echo "         Install it from https://ollama.com/download"
elif ! ollama list >/dev/null 2>&1; then
  echo "WARNING: Ollama is installed but not running. Start it with: ollama serve"
elif ! ollama list 2>/dev/null | awk 'NR > 1 {print $1}' | grep -qx 'qwen3:4b'; then
  echo "WARNING: qwen3:4b is not pulled. Run: ollama pull qwen3:4b"
else
  echo "OK: Node.js $NODE_VERSION, Ollama and qwen3:4b are available."
fi

# ---------------------------------------------------------------- install

echo
echo "==> Installing backend dependencies (uv sync)..."
(cd "$BACKEND_DIR" && uv sync)

echo "==> Installing frontend dependencies (npm install)..."
(cd "$FRONTEND_DIR" && npm install --no-fund --no-audit)

# ---------------------------------------------------------------- lifecycle

BACKEND_PID=""
FRONTEND_PID=""

kill_tree() {
  local pid="${1:-}"
  local child

  [ -z "$pid" ] && return 0

  if command -v pgrep >/dev/null 2>&1; then
    while IFS= read -r child; do
      [ -n "$child" ] && kill_tree "$child"
    done < <(pgrep -P "$pid" 2>/dev/null || true)
  fi

  kill -TERM "$pid" 2>/dev/null || true
}

cleanup() {
  local status=$?

  trap - EXIT INT TERM
  echo
  echo "==> Shutting down Weather Agent..."

  kill_tree "$FRONTEND_PID"
  kill_tree "$BACKEND_PID"

  wait 2>/dev/null || true
  exit "$status"
}

trap cleanup EXIT INT TERM

# ---------------------------------------------------------------- start

echo
echo "==> Starting backend on http://localhost:8000 ..."
(cd "$BACKEND_DIR" && exec uv run weather-api) &
BACKEND_PID=$!

echo "==> Starting frontend on http://localhost:5173 ..."
(cd "$FRONTEND_DIR" && exec npm run dev) &
FRONTEND_PID=$!

cat <<'EOF'

──────────────────────────────────────────────────────────────
  Weather Agent is starting

  UI:    http://localhost:5173
  API:   http://localhost:8000
  Docs:  http://localhost:8000/docs

  Press Ctrl+C to stop both services.
──────────────────────────────────────────────────────────────
EOF

# If either service exits (including a startup failure), stop the other.
set +e
wait -n
status=$?
set -e

echo "==> A service exited (status $status)."
exit "$status"
