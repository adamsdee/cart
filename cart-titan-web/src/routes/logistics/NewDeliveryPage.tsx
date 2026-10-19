import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, postJson } from "../../shared/api/client";
import { PageHeader } from "../../shared/ui/PageHeader";
import { useAuth } from "../../shared/auth/AuthContext";

type Sale = {
  source_ref: string;
  revision: string;
  receipt_number: string;
  branch: string;
  placed_at: string;
  currency: string;
  total: string;
  customer: { name: string; phone: string; email: string };
  address: { address_1: string; address_2: string; city: string };
  lines: Array<{
    source_line_id: string;
    sku: string | null;
    name: string;
    quantity: string;
    line_total: string;
  }>;
  existing_order_id: string | null;
};
type Area = { code: string; label: string; state_code: string };
export function NewDeliveryPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [reference, setReference] = useState("");
  const [sale, setSale] = useState<Sale | null>(null);
  const allowed = Boolean(user?.permissions.includes("provider.assign"));
  const lookup = useMutation({
    mutationFn: () =>
      api<Sale>(
        `/delivery-intake/sale?reference=${encodeURIComponent(reference.trim())}`,
      ),
    onSuccess: setSale,
  });
  const areas = useQuery({
    queryKey: ["delivery-intake", "areas"],
    queryFn: () => api<{ items: Area[] }>("/delivery-intake/areas"),
    enabled: allowed && Boolean(sale) && !sale?.existing_order_id,
  });
  const create = useMutation({
    mutationFn: (body: object) =>
      postJson<{ order_operation_id: string }>("/delivery-intake", body),
    onSuccess: (result) => navigate(`/logistics/${result.order_operation_id}`),
  });
  if (!allowed)
    return (
      <p>
        Delivery intake is available to staff who assign logistics partners.
      </p>
    );
  return (
    <div className="route-stack">
      <PageHeader
        kicker="Logistics"
        title="New delivery"
        copy="Find an existing paid POS sale and add its delivery destination."
        actions={
          <Link
            className="dub-button dub-button-secondary"
            style={{ textDecoration: "none" }}
            to="/logistics"
          >
            Back to Logistics
          </Link>
        }
      />
      <section className="order-detail-card">
        <h2>Find the sale</h2>
        <form
          className="detail-form-grid"
          onSubmit={(event) => {
            event.preventDefault();
            setSale(null);
            create.reset();
            lookup.mutate();
          }}
        >
          <label>
            POS receipt number
            <input
              required
              minLength={3}
              maxLength={160}
              value={reference}
              onChange={(event) => setReference(event.target.value)}
              placeholder="Enter the full receipt number"
            />
          </label>
          <div>
            <button
              className="dub-button"
              disabled={
                lookup.isPending ||
                create.isPending ||
                reference.trim().length < 3
              }
            >
              {lookup.isPending ? "Looking up…" : "Find sale"}
            </button>
          </div>
          {lookup.error ? (
            <p role="alert" className="form-error">
              {lookup.error.message}
            </p>
          ) : null}
        </form>
      </section>
      {sale ? (
        <section className="order-detail-card" key={sale.revision}>
          <h2>{sale.receipt_number}</h2>
          <p>
            {sale.branch} · Paid · {sale.currency}{" "}
            {Number(sale.total).toLocaleString("en-NG")} ·{" "}
            {new Date(sale.placed_at).toLocaleDateString("en-NG", {
              timeZone: "Africa/Lagos",
            })}
          </p>
          <p>
            {sale.customer.name || "Recipient details needed"}
            {sale.customer.phone ? ` · ${sale.customer.phone}` : ""}
          </p>
          <div className="order-detail-table-wrap">
            <table className="order-detail-table">
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Quantity</th>
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {sale.lines.map((line) => (
                  <tr key={line.source_line_id}>
                    <td>
                      {line.name}
                      <small
                        className="row-subtitle"
                        style={{ display: "block" }}
                      >
                        {line.sku}
                      </small>
                    </td>
                    <td>{line.quantity}</td>
                    <td>{Number(line.line_total).toLocaleString("en-NG")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {sale.existing_order_id ? (
            <p>
              This sale already has a delivery record.{" "}
              <Link to={`/logistics/${sale.existing_order_id}`}>
                Open delivery
              </Link>
            </p>
          ) : (
            <form
              className="detail-form-grid"
              onSubmit={(event) => {
                event.preventDefault();
                if (create.isPending) return;
                const form = new FormData(event.currentTarget);
                create.mutate({
                  source_ref: sale.source_ref,
                  revision: sale.revision,
                  origin: form.get("origin"),
                  goods_at_buybetter: form.get("goods") === "on",
                  area_code: form.get("area"),
                  address_1: form.get("address_1"),
                  address_2: form.get("address_2"),
                  recipient_name: form.get("name"),
                  recipient_phone: form.get("phone"),
                });
              }}
            >
              <h3 className="detail-form-span">Delivery destination</h3>
              <label>
                Purchase origin
                <select name="origin" defaultValue="walk-in">
                  <option value="walk-in">Walk-in</option>
                  <option value="consultation">Consultation</option>
                </select>
              </label>
              {!sale.customer.name ? (
                <label>
                  Recipient name
                  <input required name="name" maxLength={255} />
                </label>
              ) : null}
              {!sale.customer.phone ? (
                <label>
                  Recipient phone
                  <input required name="phone" type="tel" maxLength={80} />
                </label>
              ) : null}
              <label>
                Street address
                <input
                  required
                  name="address_1"
                  defaultValue={sale.address.address_1}
                  minLength={3}
                  maxLength={255}
                />
              </label>
              <label>
                Address line 2 (optional)
                <input
                  name="address_2"
                  defaultValue={sale.address.address_2}
                  maxLength={255}
                />
              </label>
              <label>
                Delivery area
                <select name="area" required defaultValue="">
                  <option value="">Select area</option>
                  {areas.data?.items.map((area) => (
                    <option key={area.code} value={area.code}>
                      {area.label} · {area.state_code}
                    </option>
                  ))}
                </select>
              </label>
              {areas.error ? (
                <p role="alert">
                  {areas.error.message}{" "}
                  <button type="button" onClick={() => void areas.refetch()}>
                    Retry areas
                  </button>
                </p>
              ) : null}
              <label
                className="detail-form-span"
                style={{ display: "flex", alignItems: "center", gap: 8 }}
              >
                <input
                  required
                  type="checkbox"
                  name="goods"
                  style={{ width: "auto", minHeight: 0, margin: 0 }}
                />
                The goods are still at BuyBetter and need delivery
              </label>
              <p className="muted detail-form-span">
                The receipt total stays unchanged. Use the existing payment
                process if a separate delivery charge is due.
              </p>
              {create.error ? (
                <p role="alert" className="form-error">
                  {create.error.message}
                </p>
              ) : null}
              <div className="detail-form-actions detail-form-actions-span">
                <button
                  className="dub-button"
                  disabled={
                    create.isPending ||
                    areas.isPending ||
                    !areas.data?.items.length
                  }
                >
                  {create.isPending ? "Creating…" : "Create delivery"}
                </button>
              </div>
            </form>
          )}
        </section>
      ) : null}
    </div>
  );
}
