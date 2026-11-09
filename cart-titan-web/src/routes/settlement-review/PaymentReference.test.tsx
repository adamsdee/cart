import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { PaymentReference } from "./PaymentReference";

afterEach(cleanup);

describe("payout payment references", () => {
  it("shows the actual Paystack reference first and retains the stable ID", () => {
    render(<PaymentReference providerCode="paystack" payment={{ transaction_reference: "123456789", alternate_references: ["bb_checkout_000123", "ORDER-123"] }} />);
    expect(screen.getByText("bb_checkout_000123").tagName).toBe("STRONG");
    expect(screen.getByText("Paystack transaction ID: 123456789")).toBeInTheDocument();
    expect(screen.queryByText("ORDER-123")).not.toBeInTheDocument();
  });

  it("identifies missing reference data without inventing a reference from the ID", () => {
    render(<PaymentReference providerCode="paystack" payment={{ transaction_reference: "123456789", alternate_references: [] }} />);
    expect(screen.getByText("Paystack transaction ID")).toBeInTheDocument();
    expect(screen.getByText("123456789")).toBeInTheDocument();
    expect(screen.getByText("Transaction reference unavailable")).toBeInTheDocument();
  });

  it("preserves references already used as the row identity", () => {
    render(<PaymentReference providerCode="paystack" payment={{ transaction_reference: "bb_checkout_000123", alternate_references: ["ORDER-123"] }} />);
    expect(screen.getByText("bb_checkout_000123").tagName).toBe("STRONG");
    expect(screen.queryByText(/Paystack transaction ID/)).not.toBeInTheDocument();
  });

  it("keeps another provider's numeric reference unchanged", () => {
    render(<PaymentReference providerCode="opay" payment={{ transaction_reference: "000123456789", alternate_references: ["ORDER-123"] }} />);
    expect(screen.getByText("000123456789").tagName).toBe("STRONG");
    expect(screen.queryByText("ORDER-123")).not.toBeInTheDocument();
  });
});
