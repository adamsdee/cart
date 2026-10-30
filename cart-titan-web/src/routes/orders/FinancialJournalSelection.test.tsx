import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "../../shared/api/client";
import { FinancialPaymentConfirmation } from "./FinancialPaymentConfirmation";

vi.mock("../../shared/api/client", () => ({ api: vi.fn(), apiBlob: vi.fn() }));
afterEach(() => { cleanup(); vi.resetAllMocks(); });

it("requires Finance to choose the actual business account and sends that identity with the receipt", async () => {
  vi.mocked(api).mockResolvedValue({ items: [{ id: 7, name: "Business Bank" }, { id: 8, name: "Second Business Bank" }] });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <FinancialPaymentConfirmation orderId="order-1" amount="1000.00" currency="NGN" decisionHash="approved-decision"
      journalRequired refresh={vi.fn().mockResolvedValue(undefined)} onBusyChange={vi.fn()} />
  </QueryClientProvider>);
  const select = await screen.findByRole("combobox", { name: "Business account" });
  await screen.findByRole("option", { name: "Business Bank" });
  expect(select).toHaveValue("");
  fireEvent.change(screen.getByLabelText("Bank or transfer provider"), { target: { value: "Customer bank" } });
  fireEvent.change(screen.getByLabelText("Transfer reference"), { target: { value: "REFUND-123" } });
  fireEvent.change(screen.getByLabelText("Transfer date and time"), { target: { value: "2026-10-29T09:00" } });
  fireEvent.change(screen.getByLabelText("Transfer receipt"), { target: { files: [new File(["%PDF-1.7 receipt"], "proof.pdf", { type: "application/pdf" })] } });
  fireEvent.click(screen.getByRole("checkbox"));
  expect(screen.getByRole("button", { name: "Confirm refund paid" })).toBeDisabled();
  fireEvent.change(select, { target: { value: "8" } });
  expect(screen.getByRole("button", { name: "Confirm refund paid" })).toBeEnabled();
  fireEvent.submit(screen.getByRole("form", { name: "Confirm bank refund paid" }));
  await waitFor(() => expect(api).toHaveBeenCalledTimes(2));
  expect((vi.mocked(api).mock.calls[1][1]?.body as FormData).get("journal_id")).toBe("8");
});
