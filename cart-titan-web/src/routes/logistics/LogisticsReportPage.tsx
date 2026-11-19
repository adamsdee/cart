import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, apiBlob } from "../../shared/api/client";
import { useAuth } from "../../shared/auth/AuthContext";
import { PageHeader } from "../../shared/ui/PageHeader";
import { LoadingState, ErrorState } from "../../shared/ui/StateViews";

type Report = {
  as_of: string;
  start: string;
  through: string;
  current_total: number;
  current_by_provider: Array<{
    provider: string;
    preparing: number;
    in_progress: number;
    held: number;
    received_back: number;
  }>;
  recorded_outcomes: {
    delivered_provider_assignments: number;
    collected_orders: number;
    physical_receipts: number;
    delivered_by_provider: Array<{
      provider: string;
      delivered_assignments: number;
    }>;
  };
  limits: string[];
};
type NativeSales = {
  total: number;
  items: Array<{ status: string; fulfillment_ready: boolean }>;
};
const lagosDate = (date: Date) =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: "Africa/Lagos",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);

export function LogisticsReportPage() {
  const { user } = useAuth();
  const allowed = Boolean(
    user?.permissions.includes("queue.read") &&
    user.permissions.includes("order.read"),
  );
  const nativeAccess = Boolean(user?.permissions.includes("consult_sale.read"));
  const [start, setStart] = useState(
    lagosDate(new Date(Date.now() - 6 * 86400000)),
  );
  const [through, setThrough] = useState(lagosDate(new Date()));
  const [downloadError, setDownloadError] = useState("");
  const [downloading, setDownloading] = useState(false);
  const query = useQuery({
    queryKey: ["logistics-report", start, through],
    enabled: allowed && Boolean(start && through),
    queryFn: () =>
      api<Report>(
        `/logistics-report?start=${encodeURIComponent(start)}&through=${encodeURIComponent(through)}`,
      ),
  });
  const native = useQuery({
    queryKey: ["consult-sales"],
    enabled: allowed && nativeAccess,
    retry: false,
    queryFn: () => api<NativeSales>("/consult-intake"),
  });
  if (!allowed)
    return <p>You need queue and order access to view this report.</p>;
  async function download() {
    setDownloading(true);
    setDownloadError("");
    try {
      const blob = await apiBlob("/logistics-report/exceptions.csv");
      if (!blob) throw new Error("The export is unavailable");
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "current-delivery-exceptions.csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      setDownloadError(
        error instanceof Error
          ? error.message
          : "The export could not be downloaded",
      );
    } finally {
      setDownloading(false);
    }
  }
  return (
    <div
      className="route-stack"
      style={{ minWidth: 0, fontSize: 14, lineHeight: "22px" }}
    >
      <PageHeader
        kicker="Logistics"
        title="Delivery report"
        copy="Current work and recorded outcomes, without another spreadsheet."
        actions={
          <>
            <Link className="dub-button dub-button-outline" to="/orders">
              Back to Orders
            </Link>
            <button
              className="dub-button dub-button-outline"
              disabled={downloading}
              onClick={download}
            >
              Download current exceptions CSV
            </button>
          </>
        }
      />
      <section className="order-detail-card detail-form-stack">
        <form
          className="detail-form-grid"
          onSubmit={(event) => event.preventDefault()}
        >
          <label>
            From
            <input
              type="date"
              value={start}
              onChange={(event) => setStart(event.target.value)}
              required
            />
          </label>
          <label>
            Through
            <input
              type="date"
              value={through}
              onChange={(event) => setThrough(event.target.value)}
              required
            />
          </label>
          <p className="detail-form-span">
            Lagos dates, inclusive. These dates filter recorded outcomes only;
            current work and the CSV cover all dates.
          </p>
        </form>
      </section>
      {downloadError ? <p role="alert">{downloadError}</p> : null}
      {!start || !through ? (
        <p>Choose both dates to view recorded outcomes.</p>
      ) : query.isPending ? (
        <LoadingState label="Loading delivery report" />
      ) : query.error ? (
        <ErrorState
          message={query.error.message}
          onRetry={() => void query.refetch()}
        />
      ) : query.data ? (
        <>
          <section className="order-detail-card detail-form-stack">
            <h2>Current work · all dates</h2>
            <p>
              {query.data.current_total.toLocaleString("en-NG")} current records
              · as of{" "}
              {new Date(query.data.as_of).toLocaleString("en-NG", {
                timeZone: "Africa/Lagos",
              })}{" "}
              Lagos time.
            </p>
            <p>
              Current saved stages and assigned provider. Imported stages do not
              prove physical movement.
            </p>
            <div
              className="order-detail-table-wrap"
              style={{ overflowX: "auto", minWidth: 0 }}
              role="region"
              aria-label="Current work by provider"
              tabIndex={0}
            >
              <table className="order-detail-table">
                <thead>
                  <tr>
                    <th>Current provider</th>
                    <th>Assigned / preparing</th>
                    <th>In progress</th>
                    <th>On hold</th>
                    <th>Received back</th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.current_by_provider.map((row) => (
                    <tr key={row.provider}>
                      <td>{row.provider}</td>
                      <td>{row.preparing.toLocaleString("en-NG")}</td>
                      <td>{row.in_progress.toLocaleString("en-NG")}</td>
                      <td>{row.held.toLocaleString("en-NG")}</td>
                      <td>{row.received_back.toLocaleString("en-NG")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p>Scroll the table sideways for all columns.</p>
            <p>
              Received back means a recorded physical receipt in the current
              attempt. It is separate from the other columns; any financial hold
              remains visible in the CSV.
            </p>
            <Link to="/follow-ups">
              Review follow-ups and unassigned exceptions
            </Link>
          </section>
          <section className="order-detail-card detail-form-stack">
            <h2>Recorded outcomes · selected dates</h2>
            <p>
              {query.data.start} through {query.data.through}, Lagos time.
            </p>
            <div className="ct-detail-rows">
              <div className="ct-detail-row">
                <span>Provider delivery reports</span>
                <strong>
                  {query.data.recorded_outcomes.delivered_provider_assignments.toLocaleString(
                    "en-NG",
                  )}
                </strong>
              </div>
              <div className="ct-detail-row">
                <span>Orders collected</span>
                <strong>
                  {query.data.recorded_outcomes.collected_orders.toLocaleString(
                    "en-NG",
                  )}
                </strong>
              </div>
              <div className="ct-detail-row">
                <span>Physical return receipts</span>
                <strong>
                  {query.data.recorded_outcomes.physical_receipts.toLocaleString(
                    "en-NG",
                  )}
                </strong>
              </div>
            </div>
            <p>
              Recorded actions, not inferred trips or success rates. Repeated
              delivery reports for one assignment count once; repeat collections
              of one order count once within this window.
            </p>
            {query.data.recorded_outcomes.delivered_by_provider.length ? (
              <div
                className="order-detail-table-wrap"
                style={{ overflowX: "auto", minWidth: 0 }}
              >
                <table className="order-detail-table">
                  <thead>
                    <tr>
                      <th>Provider recorded on delivery report</th>
                      <th>Delivered assignments</th>
                    </tr>
                  </thead>
                  <tbody>
                    {query.data.recorded_outcomes.delivered_by_provider.map(
                      (row) => (
                        <tr key={row.provider}>
                          <td>{row.provider}</td>
                          <td>
                            {row.delivered_assignments.toLocaleString("en-NG")}
                          </td>
                        </tr>
                      ),
                    )}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>No provider delivery reports were recorded in this window.</p>
            )}
          </section>
        </>
      ) : null}
      <section className="order-detail-card detail-form-stack">
        <h2>WhatsApp sales · Odoo</h2>
        {!nativeAccess ? (
          <p>
            WhatsApp sale counts are not available for this account. No
            pending-sale count is assumed.
          </p>
        ) : native.isPending ? (
          <p>Loading Odoo sales…</p>
        ) : native.error ? (
          <p role="status">
            Odoo sales are unavailable. No pending-sale count is assumed.
          </p>
        ) : native.data ? (
          <>
            <p>
              Latest {native.data.items.length} of {native.data.total} Odoo
              sales checked; this is a bounded view, not a count of all pending
              sales.
            </p>
            <p>
              {
                native.data.items.filter(
                  (row) => !row.fulfillment_ready && row.status !== "cancelled",
                ).length
              }{" "}
              need sale, payment or stock review within this checked list.
            </p>
            <Link to="/logistics/whatsapp">Open WhatsApp sales</Link>
          </>
        ) : null}
      </section>
      <p>
        Optional proof files and rider names do not change completion counts.
        Provider ratings remain available in the existing performance view.
      </p>
    </div>
  );
}
