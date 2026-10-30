import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../../shared/api/client";
import { FinancialPaymentConfirmation } from "./FinancialPaymentConfirmation";

vi.mock("../../shared/api/client", () => ({ api: vi.fn(), apiBlob: vi.fn() }));
afterEach(cleanup);
beforeEach(() => { vi.clearAllMocks(); vi.mocked(api).mockResolvedValue({}); });

function show(confirmation?: Parameters<typeof FinancialPaymentConfirmation>[0]["confirmation"], purpose: "refund" | "additional_payment" = "refund") {
  const refresh = vi.fn().mockResolvedValue(undefined);
  render(<QueryClientProvider client={new QueryClient()}><FinancialPaymentConfirmation orderId="order-1"
    amount="10000.00" currency="NGN" decisionHash="decision-1" purpose={purpose} confirmation={confirmation} refresh={refresh} onBusyChange={vi.fn()} /></QueryClientProvider>);
  return refresh;
}

it("requires the receipt and an explicit paid confirmation separate from approval", async () => {
  const refresh = show();
  const submit = screen.getByRole("button", { name: "Confirm refund paid" });
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Bank or transfer provider"), { target: { value: "Test Bank" } });
  fireEvent.change(screen.getByLabelText("Transfer reference"), { target: { value: "TX-12345" } });
  fireEvent.change(screen.getByLabelText("Transfer date and time"), { target: { value: "2026-10-26T11:00" } });
  const file = new File(["%PDF-1.7 test transfer"], "transfer.pdf", { type: "application/pdf" });
  fireEvent.change(screen.getByLabelText("Transfer receipt"), { target: { files: [file] } });
  expect(submit).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox"));
  expect(submit).toBeEnabled();
  fireEvent.submit(screen.getByRole("form", { name: "Confirm bank refund paid" }));
  await waitFor(() => expect(api).toHaveBeenCalledOnce());
  const [path, options] = vi.mocked(api).mock.calls[0];
  expect(path).toBe("/orders/order-1/stock-resolutions/refund-paid");
  const body = options!.body as FormData;
  expect(body.get("amount")).toBe("10000.00");
  expect(body.get("confirmed")).toBe("true");
  expect(body.get("currency")).toBe("NGN");
  expect(body.get("receipt_file")).toBe(file);
  await waitFor(() => expect(refresh).toHaveBeenCalled());
});

it("shows the Finance confirmation source and keeps native completion separate", () => {
  show({ id: "proof-1", source: "finance_manual", amount: "10000.00", currency: "NGN", bank_name: "Test Bank",
    reference: "TX-12345", paid_at: "2026-10-26T11:00:00Z", confirmed_by: "finance@example.test", confirmed_at: "2026-10-26T11:01:00Z" });
  expect(screen.getByRole("heading", { name: "Refund paid · Finance confirmed" })).toBeInTheDocument();
  expect(screen.getByText(/It is not an automatic bank check/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Download transfer receipt" })).toBeInTheDocument();
  expect(screen.queryByRole("form", { name: "Confirm bank refund paid" })).not.toBeInTheDocument();
});

it("rejects an oversized receipt before submission", () => {
  show();
  const file = new File([new Uint8Array(5 * 1024 * 1024 + 1)], "large.pdf", { type: "application/pdf" });
  fireEvent.change(screen.getByLabelText("Transfer receipt"), { target: { files: [file] } });
  expect(screen.getByRole("alert")).toHaveTextContent("Keep the receipt under 5 MB");
  expect(screen.getByRole("button", { name: "Confirm refund paid" })).toBeDisabled();
  expect(api).not.toHaveBeenCalled();
});


it("uses the same receipt and separate confirmation for an extra customer payment",async()=>{
  show(undefined,"additional_payment");
  expect(screen.getByRole("heading",{name:"Confirm additional payment received"})).toBeInTheDocument();
  expect(screen.queryByText(/Refund due:/)).not.toBeInTheDocument();
  const submit=screen.getByRole("button",{name:"Confirm payment received"});expect(submit).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Bank or transfer provider"),{target:{value:"Customer bank"}});
  fireEvent.change(screen.getByLabelText("Transfer reference"),{target:{value:"EXTRA-RECEIVED-1"}});
  fireEvent.change(screen.getByLabelText("Transfer date and time"),{target:{value:"2026-10-26T11:00"}});
  const file=new File(["%PDF-1.7 extra payment"],"customer-payment.pdf",{type:"application/pdf"});
  fireEvent.change(screen.getByLabelText("Transfer receipt"),{target:{files:[file]}});
  expect(submit).toBeDisabled();fireEvent.click(screen.getByRole("checkbox"));
  expect(screen.getByText(/customer’s additional payment was received/)).toBeInTheDocument();
  fireEvent.submit(screen.getByRole("form",{name:"Confirm additional payment received"}));
  await waitFor(()=>expect(api).toHaveBeenCalledOnce());
  const [path,options]=vi.mocked(api).mock.calls[0];
  expect(path).toBe("/orders/order-1/stock-resolutions/additional-payment-received");
  expect((options!.body as FormData).get("receipt_file")).toBe(file);
});

it("labels a received extra payment independently of native stock corrections",()=>{
  show({id:"extra-1",purpose:"additional_payment",source:"finance_manual",amount:"10000.00",currency:"NGN",
    bank_name:"Customer bank",reference:"EXTRA-1",paid_at:"2026-10-26T11:00:00Z",confirmed_by:"finance@example.test",confirmed_at:"2026-10-26T11:01:00Z"},"additional_payment");
  expect(screen.getByRole("heading",{name:"Additional payment received · Finance confirmed"})).toBeInTheDocument();
  expect(screen.queryByText(/Refund paid/)).not.toBeInTheDocument();
  expect(screen.getByText(/Order changes must still finish/)).toBeInTheDocument();
});
