import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ReturnReceipt } from "./ReturnReceipt";
afterEach(() => {cleanup(); vi.unstubAllGlobals();});
it("requires physical receipt and preserves the form on errors", async () => {
  const fetcher = vi.fn(async () => new Response(JSON.stringify({detail:"Order changed. Refresh and review."}), {status:409}));
  vi.stubGlobal("fetch", fetcher);
  render(<QueryClientProvider client={new QueryClient()}><ReturnReceipt orderId="fixture" available /></QueryClientProvider>);
  fireEvent.click(screen.getByText("Receive returned parcel"));
  fireEvent.change(screen.getByLabelText("Parcel condition"), {target:{value:"damaged"}});
  fireEvent.change(screen.getByLabelText("Return reason"), {target:{value:"Carrier returned parcel"}});
  expect(screen.getByText("Record receipt")).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByText("Record receipt"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Order changed");
  expect(screen.getByLabelText("Return reason")).toHaveValue("Carrier returned parcel");
  expect(fetcher).toHaveBeenCalledTimes(1);
  const [url, options] = fetcher.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toContain('/deliveries/fixture/receive-return');
  expect(JSON.parse(String(options.body))).toEqual({condition:"damaged",reason:"Carrier returned parcel",physically_received:true});
});
it("does not offer receipt when the lifecycle or permission does not allow it", () => {
  render(<QueryClientProvider client={new QueryClient()}><ReturnReceipt orderId="fixture" available={false} /></QueryClientProvider>);
  expect(screen.queryByText("Receive returned parcel")).not.toBeInTheDocument();
});

it("requires a fresh physical confirmation after navigating to another parcel", () => {
  const client = new QueryClient();
  const form = (id: string) => <QueryClientProvider client={client}><ReturnReceipt orderId={id} available /></QueryClientProvider>;
  const {rerender} = render(form("first"));
  fireEvent.click(screen.getByText("Receive returned parcel"));
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.change(screen.getByLabelText("Return reason"), {target:{value:"First parcel reason"}});
  rerender(form("second"));
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  fireEvent.click(screen.getByText("Receive returned parcel"));
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  expect(screen.getByLabelText("Return reason")).toHaveValue("");
  expect(screen.getByText("Record receipt")).toBeDisabled();
});
