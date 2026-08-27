import type { ReactNode } from "react";

export const PageHeader = ({ kicker, title, copy, actions }: { kicker: string; title: string; copy?: string; actions?: ReactNode }) => (
  <header className="dub-topbar">
    <div>
      <div className="dub-pill-row">
        <span className="dub-feature-pill dub-pill-orange">{kicker}</span>
      </div>
      <h1 className="dub-display dub-display-wide">{title}</h1>
      {copy ? <p className="dub-lead">{copy}</p> : null}
    </div>
    {actions ? <div className="dub-actions">{actions}</div> : null}
  </header>
);
