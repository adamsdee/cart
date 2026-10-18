import { notifyToast } from "../ui/toastEvents";

export const API_BASE_URL = import.meta.env.VITE_CART_TITAN_API_URL || "/api";
export const AUTH_UNAUTHORIZED_EVENT = "cart-titan:unauthorized";

const readCookie = (name: string) =>
  document.cookie
    .split("; ")
    .find((part) => part.startsWith(`${name}=`))
    ?.split("=")
    .slice(1)
    .join("=") || "";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

type RequestOptions = RequestInit & {
  allowUnauthorized?: boolean;
};

export const api = async <T>(path: string, options: RequestOptions = {}): Promise<T> => {
  const { allowUnauthorized = false, headers = {}, ...rest } = options;
  const method = (rest.method || "GET").toUpperCase();
  const csrfToken = readCookie("cart_titan_csrf");
  const isFormBody = rest.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    credentials: "include",
    headers: {
      ...(isFormBody ? {} : { "Content-Type": "application/json" }),
      ...(method !== "GET" && method !== "HEAD" && method !== "OPTIONS" && csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
      ...headers,
    },
  });

  if (response.status === 401 && allowUnauthorized) {
    return null as T;
  }

  if (response.status === 204) {
    return null as T;
  }

  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }

  if (!response.ok) {
    if (response.status === 401 && !allowUnauthorized) {
      window.dispatchEvent(new CustomEvent(AUTH_UNAUTHORIZED_EVENT, { detail: { path } }));
    }
    const message =
      typeof body === "object" && body && "detail" in body
        ? String((body as { detail?: unknown }).detail || "Request failed")
        : typeof body === "string" && body
        ? body
        : "Request failed";
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      notifyToast({ title: "Action failed", message, tone: "error" });
    }
    throw new ApiError(message, response.status);
  }

  return body as T;
};

export const apiBlob = async (path: string, options: RequestOptions = {}) => {
  const { allowUnauthorized = false, headers = {}, ...rest } = options;
  const method = (rest.method || "GET").toUpperCase();
  const csrfToken = readCookie("cart_titan_csrf");
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(method !== "GET" && method !== "HEAD" && method !== "OPTIONS" && csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
      ...headers,
    },
  });

  if (response.status === 401 && allowUnauthorized) {
    return null;
  }

  if (!response.ok) {
    if (response.status === 401 && !allowUnauthorized) {
      window.dispatchEvent(new CustomEvent(AUTH_UNAUTHORIZED_EVENT, { detail: { path } }));
    }
    const text = await response.text();
    let body: unknown = null;
    try {
      body = text ? JSON.parse(text) : null;
    } catch {
      body = text;
    }
    const message =
      typeof body === "object" && body && "detail" in body
        ? String((body as { detail?: unknown }).detail || "Download failed")
        : typeof body === "string" && body
          ? body
          : "Download failed";
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      notifyToast({ title: "Action failed", message, tone: "error" });
    }
    throw new ApiError(message, response.status);
  }

  return response.blob();
};

export const postJson = <T>(path: string, payload?: unknown) =>
  api<T>(path, {
    method: "POST",
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });

export const putJson = <T>(path: string, payload: unknown) =>
  api<T>(path, {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const patchJson = <T>(path: string, payload: unknown) =>
  api<T>(path, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
