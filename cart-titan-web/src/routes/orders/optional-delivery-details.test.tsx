import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { OptionalDeliveryDetails } from "./OptionalDeliveryDetails";
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
it("saves optional fields and an attachment separately, using a repeat-safe attempt identity", async () => {
  const writes: FormData[] = [];
  const fetcher = vi.fn(async (_url: string, options?: RequestInit) => {
    if (options?.method === "POST") { writes.push(options.body as FormData); return new Response(JSON.stringify({ detail: "Storage temporarily unavailable" }), { status: 503 }); }
    return new Response(JSON.stringify({ assignment_id: "attempt-1", attempt_number: 1, items: [] }));
  });
  vi.stubGlobal("fetch", fetcher);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><OptionalDeliveryDetails orderId="order-1" canCapture /></QueryClientProvider>);
  await waitFor(() => expect(screen.getByText("Add delivery details (optional)")).toBeEnabled());
  fireEvent.click(screen.getByText("Add delivery details (optional)"));
  client.setQueryData(["orders", "order-1", "delivery-details"], { assignment_id: "attempt-2", attempt_number: 2, items: [] });
  const form = screen.getByRole("form", { name: "Optional delivery details" });
  expect(form.querySelectorAll("[required]")).toHaveLength(0);
  fireEvent.change(screen.getByLabelText("Rider name (optional)"), { target: { value: "Example rider" } });
  fireEvent.change(screen.getByLabelText("Supporting photo or document (optional)"), { target: { files: [new File(["%PDF-1.7"], "example.pdf", { type: "application/pdf" })] } });
  await waitFor(() => expect(screen.getByText("Save available details")).not.toBeDisabled());
  fireEvent.click(screen.getByText("Save available details"));
  await screen.findByRole("alert");
  expect(writes[0].get("rider_name")).toBe("Example rider");
  expect(writes[0].get("expected_assignment_id")).toBe("attempt-1");
  expect(writes[0].get("expected_attempt")).toBe("1");
  expect(screen.getByLabelText("Rider name (optional)")).toHaveValue("Example rider");
  fireEvent.click(screen.getByText("Save available details"));
  await waitFor(() => expect(writes).toHaveLength(2));
  expect(writes[1].get("request_id")).toBe(writes[0].get("request_id"));
  expect(fetcher.mock.calls.filter(([url]) => /status-update|handover|workflow/.test(url))).toHaveLength(0);
});
