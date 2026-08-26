import type { ReactNode } from "react";

export const PageHeader = ({ kicker, title, copy, actions }: { kicker: string; title: string; copy?: string; actions?: ReactNode }) => (
  <header className="dub-card hero-card">
    <div>
      <p className="dub-card-label">{kicker}</p>
      <h1>{title}</h1>
      {copy ? <p className="muted">{copy}</p> : null}
    </div>
    {actions ? <div className="hero-actions">{actions}</div> : null}
  </header>
);
