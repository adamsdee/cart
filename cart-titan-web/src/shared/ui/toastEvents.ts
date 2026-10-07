export type ToastTone = "error" | "warning" | "success";

export type ToastPayload = {
  title?: string;
  message: string;
  tone?: ToastTone;
};

export const CART_TITAN_TOAST_EVENT = "cart-titan:toast";

export const notifyToast = (payload: ToastPayload) => {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<ToastPayload>(CART_TITAN_TOAST_EVENT, { detail: payload }));
};
