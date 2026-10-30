import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, postJson } from "../../shared/api/client";
import { CustomerDecisionForm } from "./StockDecision";
import type { StockCase } from "./StockResolution";

vi.mock("../../shared/api/client", () => ({ api: vi.fn(), postJson: vi.fn() }));
afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(postJson).mockResolvedValue({});
  vi.mocked(api).mockResolvedValue({ items: [
    { product_ref: "cheaper", name: "Cheaper wash", sku: "CHEAP", unit_price: "5000", available_quantity: 10, currency: "NGN" },
    { product_ref: "dearer", name: "Dearer wash", sku: "DEAR", unit_price: "20000", available_quantity: 10, currency: "NGN" },
    { product_ref: "equal", name: "Equal wash", sku: "EQUAL", unit_price: "15000", available_quantity: 10, currency: "NGN" },
    { product_ref: "empty", name: "Unavailable wash", sku: "EMPTY", unit_price: "5000", available_quantity: 0, currency: "NGN" },
  ] });
});

const stock: StockCase = { id: "case-1", status: "requested", source: "warehouse", reason: "product_unavailable", note: "", events: [],
  items: [{ id: "line-1", order_line_id: "original-1", sku: "WASH", name: "Original wash", missing_quantity: 1, original_paid_amount: "15000", requested_outcome: "awaiting_customer" }] };

function show(item = stock) {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <CustomerDecisionForm item={item} orderId="order-1" orderTotal="28000" refresh={vi.fn().mockResolvedValue(undefined)} onCancel={vi.fn()} onBusyChange={vi.fn()} />
  </QueryClientProvider>);
}
function confirm() {
  fireEvent.change(screen.getByLabelText("What did the customer agree?"), { target: { value: "Customer agreed by phone" } });
  fireEvent.click(screen.getByRole("checkbox"));
}
async function replacement(name: string) {
  fireEvent.change(screen.getByPlaceholderText("Search product name or SKU"), { target: { value: "wash" } });
  fireEvent.click(await screen.findByRole("button", { name: new RegExp(name) }));
}

it("starts with the customer decision and reveals only the partial-refund fields", async () => {
  show();
  expect(screen.queryByText("3. Review and save")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save customer decision" })).toBeDisabled();
  fireEvent.click(screen.getByRole("radio", { name: "Partial refund" }));
  expect(screen.getByText("Refund customer N15,000")).toBeInTheDocument();
  expect(screen.queryByPlaceholderText("Search product name or SKU")).not.toBeInTheDocument();
  confirm(); fireEvent.click(screen.getByRole("button", { name: "Save customer decision" }));
  await waitFor(() => expect(postJson).toHaveBeenCalledWith("/orders/order-1/stock-resolutions/decision", expect.objectContaining({
    outcome: "resolve_items", customer_confirmed: true, items: [{ resolution_item_id: "line-1", outcome: "refund", replacement_product_ref: null }],
  })));
});

it("uses the whole-order amount for cancellation and sends no replacement choices", async () => {
  show(); fireEvent.click(screen.getByRole("radio", { name: "Full refund" }));
  expect(screen.getByText("Refund customer N28,000")).toBeInTheDocument();
  expect(screen.queryByText("Original wash")).not.toBeInTheDocument();
  confirm(); fireEvent.click(screen.getByRole("button", { name: "Save customer decision" }));
  await waitFor(() => expect(postJson).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ outcome: "cancel_order", items: [] })));
});

it("shows refund, extra-payment and equal-price swap results and resets consent", async () => {
  show(); fireEvent.click(screen.getByRole("radio", { name: "Swap products" }));
  expect(screen.getByRole("button", { name: "Save customer decision" })).toBeDisabled();
  await replacement("Cheaper wash"); expect(screen.getByText("Refund customer N10,000")).toBeInTheDocument();
  confirm(); expect(screen.getByRole("button", { name: "Save customer decision" })).toBeEnabled();
  await replacement("Dearer wash"); expect(screen.getByText("Customer pays N5,000")).toBeInTheDocument();
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  await replacement("Equal wash"); expect(screen.getByText("No price difference")).toBeInTheDocument();
});

it("preserves mixed replacement/refund decisions for several missing products", async () => {
  show({ ...stock, items: [...stock.items, { ...stock.items[0], id: "line-2", sku: "LOTION", name: "Original lotion", missing_quantity: 2, original_paid_amount: "10000" }] });
  fireEvent.click(screen.getByRole("radio", { name: "Swap products" }));
  fireEvent.change(screen.getByLabelText("Decision for LOTION"), { target: { value: "refund" } });
  await replacement("Cheaper wash");
  expect(screen.getByText("Refund customer N20,000")).toBeInTheDocument();
  confirm(); fireEvent.click(screen.getByRole("button", { name: "Save customer decision" }));
  await waitFor(() => expect(postJson).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ items: [
    { resolution_item_id: "line-1", outcome: "swap", replacement_product_ref: "cheaper" },
    { resolution_item_id: "line-2", outcome: "refund", replacement_product_ref: null },
  ] })));
});

it("drops stale replacement choices when changing the customer's decision", async () => {
  show(); fireEvent.click(screen.getByRole("radio", { name: "Swap products" })); await replacement("Cheaper wash"); confirm();
  fireEvent.click(screen.getByRole("radio", { name: "Partial refund" }));
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  confirm(); fireEvent.click(screen.getByRole("button", { name: "Save customer decision" }));
  await waitFor(() => expect(postJson).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ items: [
    { resolution_item_id: "line-1", outcome: "refund", replacement_product_ref: null },
  ] })));
});

it("does not offer zero stock or present an unknown original price as a zero refund", async () => {
  show({ ...stock, items: [{ ...stock.items[0], original_paid_amount: undefined }] });
  fireEvent.click(screen.getByRole("radio", { name: "Swap products" }));
  fireEvent.change(screen.getByPlaceholderText("Search product name or SKU"), { target: { value: "wash" } });
  expect(await screen.findByRole("button", { name: /Unavailable wash/ })).toBeDisabled();
  fireEvent.click(screen.getByRole("radio", { name: "Partial refund" })); confirm();
  expect(screen.getByText(/original price needs checking/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save customer decision" })).toBeDisabled();
});


it("reviews tax-inclusive native paid amounts before consent and binds the submitted version",async()=>{
  vi.mocked(api).mockImplementation(async(path)=>path.includes("money-review") ? {
    version:"native-money-v2",original_total:"28000",items:[{id:"line-1",original_paid_amount:"15000"}],
  } : {items:[]});
  show({...stock,money_review_required:true,items:[{...stock.items[0],original_paid_amount:"13953.49"}]});
  fireEvent.click(screen.getByRole("radio",{name:"Partial refund"}));
  expect(await screen.findByText("Refund customer N15,000")).toBeInTheDocument();
  expect(screen.queryByText("Refund customer N13,953.49")).not.toBeInTheDocument();
  confirm();fireEvent.click(screen.getByRole("button",{name:"Save customer decision"}));
  await waitFor(()=>expect(postJson).toHaveBeenCalledWith(expect.any(String),expect.objectContaining({money_review_version:"native-money-v2"})));
});

it("keeps a failed native money check from becoming a customer-approved refund",async()=>{
  vi.mocked(api).mockRejectedValue(new Error("Original tax differs. Finance review required."));
  show({...stock,money_review_required:true});
  fireEvent.click(screen.getByRole("radio",{name:"Partial refund"}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Original tax differs");
  confirm();expect(screen.getByRole("button",{name:"Save customer decision"})).toBeDisabled();
  expect(postJson).not.toHaveBeenCalled();
});
