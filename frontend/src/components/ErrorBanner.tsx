interface ErrorBannerProps {
  title?: string
  message: string
  hint?: string
  onRetry?: () => void
  onDismiss?: () => void
}

export function ErrorBanner({
  title = 'Something went wrong',
  message,
  hint,
  onRetry,
  onDismiss,
}: ErrorBannerProps) {
  return (
    <div className="banner" role="alert">
      <span className="banner__icon" aria-hidden="true">
        !
      </span>
      <div className="banner__body">
        <strong>{title}</strong>
        <span>{message}</span>
        {hint && <span className="banner__hint">{hint}</span>}
      </div>
      <div className="banner__actions">
        {onRetry && (
          <button type="button" className="btn btn--ghost" onClick={onRetry}>
            Retry
          </button>
        )}
        {onDismiss && (
          <button
            type="button"
            className="banner__close"
            onClick={onDismiss}
            aria-label="Dismiss"
          >
            ×
          </button>
        )}
      </div>
    </div>
  )
}
