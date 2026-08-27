import type { ReactNode } from "react";

export const LoadingState = ({ label = "Loading workspace" }: { label?: string }) => (
  <section className="dub-card empty-state" aria-live="polite">
    <p className="dub-card-label">{label}</p>
    <h2 className="dub-heading-sm">Fetching current operational truth</h2>
  </section>
);

export const ErrorState = ({ message, onRetry }: { message: string; onRetry?: () => void }) => (
  <section className="dub-card empty-state" role="alert">
    <p className="dub-card-label">Request failed</p>
    <h2 className="dub-heading-sm">{message}</h2>
    {onRetry ? (
      <button className="dub-button dub-button-outline" type="button" onClick={onRetry}>
        Retry
      </button>
    ) : null}
  </section>
);

export const EmptyState = ({ title, copy, action }: { title: string; copy?: string; action?: ReactNode }) => (
  <section className="dub-card empty-state">
    <p className="dub-card-label">No records</p>
    <h2 className="dub-heading-sm">{title}</h2>
    {copy ? <p className="muted">{copy}</p> : null}
    {action}
  </section>
);

export const BlockedState = ({ title = "Restricted workspace", copy = "This workspace is not available for your current role and permissions." }) => (
  <section className="dub-card empty-state">
    <p className="dub-card-label">Blocked</p>
    <h2 className="dub-heading-sm">{title}</h2>
    <p className="muted">{copy}</p>
  </section>
);
