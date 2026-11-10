import { useEffect, useRef, type ReactNode } from "react";

export function OrderDetailSection({ id, title, summary, attention = false, revealed = false, compact, children }: {
  id: string; title: string; summary: string; attention?: boolean; revealed?: boolean; compact: boolean; children: ReactNode;
}) {
  const ref = useRef<HTMLDetailsElement>(null);
  const touched = useRef(false);
  useEffect(() => {
    if (revealed && ref.current) { touched.current = true; ref.current.open = true; }
  }, [revealed]);
  useEffect(() => {
    // Loading evidence can resolve without leaving every untouched section open.
    // A new warning always reveals its existing controls; user-opened forms stay mounted.
    if (ref.current && (attention || !touched.current)) ref.current.open = attention;
  }, [attention]);
  if (!compact || !children) return <div id={id}>{children}</div>;
  return <details id={id} ref={ref} className="ct-detail-disclosure" data-attention={attention || undefined} aria-label={title}>
    <summary onClick={() => { touched.current = true; }}><div><h3>{title}</h3><span>{attention ? "Needs attention · " : ""}{summary}</span></div><span className="ct-detail-chevron" aria-hidden="true">⌄</span></summary>
    <div className="ct-detail-expanded">{children}</div>
  </details>;
}
