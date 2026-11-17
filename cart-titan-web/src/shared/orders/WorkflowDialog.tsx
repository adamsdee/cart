import { useEffect, useId, useRef, type ReactNode } from "react";

// Native-dialog pattern already used by settlement review, scoped to queue work.
export function WorkflowDialog({ title, context, children, close, busy = false, sheet = false, className = "" }: {
  title: string; context?: string; children: ReactNode; close: () => void; busy?: boolean; sheet?: boolean; className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  // Capture the opener before React focuses an autoFocus child on commit.
  const previous = useRef(document.activeElement instanceof HTMLElement ? document.activeElement : null);
  const heading = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (typeof dialog?.showModal === "function") dialog.showModal();
    else dialog?.setAttribute("open", "");
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      if (typeof dialog?.close === "function") dialog.close();
      document.body.style.overflow = overflow;
      // A containing modal becomes interactive again after the top layer updates.
      const opener = previous.current;
      window.requestAnimationFrame(() => { if (opener?.isConnected) opener.focus(); });
    };
  }, []);
  return <dialog ref={ref} className={`bulk-dialog${sheet ? " bulk-blocker-sheet" : ""} ${className}`} aria-labelledby={heading}
    onKeyDown={event => {
      if (event.key !== "Escape") return;
      event.preventDefault(); event.stopPropagation();
      if (!busy) close();
    }}
    onCancel={event => { event.preventDefault(); if (!busy) close(); }}>
    <header className="bulk-dialog-head">
      <div>{context && <p className="bulk-muted">{context}</p>}<h2 id={heading}>{title}</h2></div>
      <button type="button" className="bulk-close" aria-label={`Close ${title}`} disabled={busy} onClick={close}>×</button>
    </header>
    {children}
  </dialog>;
}
