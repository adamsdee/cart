import { useEffect, useRef, type ReactNode } from "react";

export const CloseableDetails = ({ className, children, dataset }: { className: string; children: ReactNode; dataset?: Record<string, string> }) => {
  const detailsRef = useRef<HTMLDetailsElement | null>(null);

  useEffect(() => {
    const close = () => {
      const details = detailsRef.current;
      if (details?.open) details.open = false;
    };
    const handlePointerDown = (event: PointerEvent) => {
      const details = detailsRef.current;
      if (details && event.target instanceof Node && !details.contains(event.target)) close();
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, []);

  return (
    <details ref={detailsRef} className={className} {...dataset}>
      {children}
    </details>
  );
};

export const closeContainingDetails = (element: Element | null) => {
  const details = element?.closest("details");
  if (details instanceof HTMLDetailsElement) details.open = false;
};
