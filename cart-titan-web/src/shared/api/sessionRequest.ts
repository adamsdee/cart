/** Shared cookie/CSRF handling; callers retain their surface-specific errors. */
export const sessionRequest = (url: string, options: RequestInit = {}): Promise<Response> => {
  const method = (options.method || "GET").toUpperCase();
  const csrfToken = document.cookie.split("; ")
    .find((part) => part.startsWith("cart_titan_csrf="))
    ?.split("=").slice(1).join("=") || "";
  return fetch(url, {
    ...options,
    credentials: "include",
    headers: {
      ...(!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
      ...options.headers,
    },
  });
};
