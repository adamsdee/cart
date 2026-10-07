import { type ReactNode, useEffect, useState } from "react";
import { CART_TITAN_TOAST_EVENT, type ToastPayload } from "./toastEvents";

type ToastState = ToastPayload & {
  id: number;
};

export const ToastProvider = ({ children }: { children: ReactNode }) => {
  const [toast, setToast] = useState<ToastState | null>(null);

  useEffect(() => {
    const handleToast = (event: Event) => {
      const detail = (event as CustomEvent<ToastPayload>).detail;
      if (!detail?.message) return;
      setToast({ id: Date.now(), tone: "error", ...detail });
    };

    window.addEventListener(CART_TITAN_TOAST_EVENT, handleToast);
    return () => window.removeEventListener(CART_TITAN_TOAST_EVENT, handleToast);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timeout = window.setTimeout(() => setToast(null), 5200);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  const toneClass = toast?.tone === "success" ? "toast-success" : toast?.tone === "warning" ? "toast-warning" : "";

  return (
    <>
      {children}
      {toast ? (
        <div key={toast.id} className={`toast toast-enter ${toneClass}`} role="status" aria-live="polite">
          <span className="toast-arrow">{toast.tone === "success" ? "✓" : "!"}</span>
          <span>
            {toast.title ? <strong>{toast.title}</strong> : null}
            <span>{toast.message}</span>
          </span>
        </div>
      ) : null}
    </>
  );
};
