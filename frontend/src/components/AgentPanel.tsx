import { useEffect, useState } from 'react'

import { ApiError, askAgent } from '../api'
import { summariseArguments } from '../format'
import type { AgentResponse } from '../types'

interface AgentPanelProps {
  city: string
}

interface AgentError {
  message: string
  hint?: string
}

export function AgentPanel({ city }: AgentPanelProps) {
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [result, setResult] = useState<AgentResponse | null>(null)
  const [error, setError] = useState<AgentError | null>(null)

  useEffect(() => {
    if (!busy) return
    setElapsed(0)
    const timer = window.setInterval(() => setElapsed((seconds) => seconds + 1), 1000)
    return () => window.clearInterval(timer)
  }, [busy])

  const suggestions = [
    `Will it rain in ${city} this week?`,
    `What is the current temperature in ${city}?`,
    `Is the UV high in ${city} today?`,
  ]

  async function submit(value: string) {
    const trimmed = value.trim()
    if (trimmed.length < 3 || busy) return

    setBusy(true)
    setError(null)
    setResult(null)
    try {
      setResult(await askAgent(trimmed))
    } catch (err) {
      if (err instanceof ApiError) {
        setError({
          message: err.message,
          hint:
            err.status === 0
              ? 'Start the API with: uv run weather-api (port 8000).'
              : err.status === 503
                ? 'Check that Ollama is running and the model is pulled.'
                : undefined,
        })
      } else {
        setError({
          message:
            err instanceof Error ? err.message : 'Something went wrong.',
        })
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <aside className="card agent" aria-label="Ask the weather agent">
      <header className="agent__head">
        <div>
          <h2>Ask the agent</h2>
          <p>Qwen3 on Ollama · may take a minute</p>
        </div>
        <span
          className={`agent__dot${busy ? ' agent__dot--busy' : ''}`}
          aria-hidden="true"
        />
      </header>

      <form
        className="agent__form"
        onSubmit={(event) => {
          event.preventDefault()
          void submit(question)
        }}
      >
        <label className="sr-only" htmlFor="question">
          Weather question
        </label>
        <textarea
          id="question"
          rows={2}
          maxLength={1000}
          value={question}
          disabled={busy}
          placeholder={`e.g. Will it rain in ${city} this week?`}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button
          className="btn btn--primary"
          type="submit"
          disabled={busy || question.trim().length < 3}
        >
          {busy ? 'Thinking…' : 'Ask'}
        </button>
      </form>

      <div className="suggestions">
        {suggestions.map((suggestion) => (
          <button
            key={suggestion}
            type="button"
            className="suggestion"
            disabled={busy}
            onClick={() => {
              setQuestion(suggestion)
              void submit(suggestion)
            }}
          >
            {suggestion}
          </button>
        ))}
      </div>

      {busy && (
        <p className="agent__progress" role="status">
          <span className="spinner" aria-hidden="true" />
          Thinking… {elapsed}s
        </p>
      )}

      {error && (
        <div className="agent__error" role="alert">
          <strong>{error.message}</strong>
          {error.hint && <span>{error.hint}</span>}
        </div>
      )}

      {result && (
        <div className="agent__result" aria-live="polite">
          <p className="agent__answer">{result.answer}</p>
          <div className="agent__tools">
            <span className="agent__tools-label">{result.model}</span>
            {result.tool_calls.map((call, index) => (
              <span
                key={`${call.name}-${index}`}
                className={`toolchip ${call.ok ? 'toolchip--ok' : 'toolchip--bad'}`}
                title={summariseArguments(call.arguments)}
              >
                {call.name}
              </span>
            ))}
          </div>
        </div>
      )}
    </aside>
  )
}
