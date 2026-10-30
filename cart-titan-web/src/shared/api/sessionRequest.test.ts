import { afterEach, expect, it, vi } from "vitest";
import { fireEvent, waitFor } from "@testing-library/react";
import { api, apiBlob, AUTH_UNAUTHORIZED_EVENT, postJson } from "./client";
import { mountSpecialSurface } from "../../special-surfaces";

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "cart_titan_csrf=; Max-Age=0; path=/";
  document.body.innerHTML = "";
});

it("protects JSON and download mutations with the session cookie and CSRF token", async () => {
  document.cookie = "cart_titan_csrf=csrf=token; path=/";
  const fetchMock = vi.fn(async () => new Response("{}", { headers: { "Content-Type":"application/json" } }));
  vi.stubGlobal("fetch", fetchMock);
  await postJson("/settings/example", { amount: 1 });
  await apiBlob("/orders/packing-slips/pdf", { method:"POST", body:"{}" });
  for (const [,options] of fetchMock.mock.calls as unknown as Array<[string,RequestInit]>) {
    expect(options.credentials).toBe("include");
    expect(new Headers(options.headers).get("X-CSRF-Token")).toBe("csrf=token");
  }
  await api("/orders");
  const reads = fetchMock.mock.calls as unknown as Array<[string,RequestInit]>;
  expect(new Headers(reads[2][1].headers).has("X-CSRF-Token")).toBe(false);
});

it("preserves expired-session notification and never retries a failed staff mutation", async () => {
  const listener = vi.fn();
  window.addEventListener(AUTH_UNAUTHORIZED_EVENT, listener);
  const fetchMock = vi.fn(async () => new Response('{"detail":"Session expired"}', { status:401 }));
  vi.stubGlobal("fetch", fetchMock);
  try {
    await expect(postJson("/orders/example/actions/picked", {})).rejects.toMatchObject({status:401,message:"Session expired"});
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(listener).toHaveBeenCalledTimes(1);
    expect(await api("/auth/me", { allowUnauthorized:true })).toBeNull();
    expect(listener).toHaveBeenCalledTimes(1);
  } finally { window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, listener); }
});

it.each(["provider", "pickup"])("keeps %s login on its own origin with the same CSRF protection", async (surface) => {
  document.cookie = "cart_titan_csrf=surface-token; path=/";
  const fetchMock = vi.fn(async (_url: string, options: RequestInit) => options.method === "POST"
    ? new Response('{"detail":"Invalid credentials"}', { status:401, headers:{"Content-Type":"application/json"} })
    : new Response('{"detail":"Not logged in"}', { status:401, headers:{"Content-Type":"application/json"} }));
  vi.stubGlobal("fetch", fetchMock);
  const root = document.createElement("div"); document.body.append(root);
  mountSpecialSurface({ app:root, surface });
  await waitFor(() => expect(root.querySelector("[data-surface-login]")).not.toBeNull());
  const form = root.querySelector<HTMLFormElement>("[data-surface-login]")!;
  form.querySelector<HTMLInputElement>("[name=email]")!.value = "staff@example.invalid";
  form.querySelector<HTMLInputElement>("[name=password]")!.value = "test-only";
  fireEvent.submit(form);
  await waitFor(() => expect(root.textContent).toContain("Invalid credentials"));
  const writes = fetchMock.mock.calls.filter(([,options]) => options.method === "POST");
  expect(writes).toHaveLength(1);
  expect(writes[0][0]).toBe(window.location.origin+"/api/auth/login");
  expect(writes[0][1].credentials).toBe("include");
  expect(new Headers(writes[0][1].headers).get("X-CSRF-Token")).toBe("surface-token");
});
