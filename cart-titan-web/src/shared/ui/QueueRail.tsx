import type { BucketSummary, FulfillmentFilter } from "../api/types";
import { titleCase } from "../formatting/format";

export const QueueRail = ({
  buckets,
  activeBucket,
  onBucketChange,
  fulfillmentFilters = [],
  activeFulfillment,
  onFulfillmentChange,
}: {
  buckets: BucketSummary[];
  activeBucket: string;
  onBucketChange: (bucket: string) => void;
  fulfillmentFilters?: FulfillmentFilter[];
  activeFulfillment?: string;
  onFulfillmentChange?: (fulfillment: string) => void;
}) => (
  <aside className="queue-rail">
    <div className="queue-rail-section">
      <p className="dub-card-label">Buckets</p>
      {buckets
        .filter((bucket) => bucket.is_visible !== false)
        .map((bucket) => (
          <button key={bucket.key} className={`queue-pill ${bucket.key === activeBucket ? "active" : ""}`} type="button" onClick={() => onBucketChange(bucket.key)}>
            <span>{bucket.label || titleCase(bucket.key)}</span>
            <strong>{bucket.count}</strong>
          </button>
        ))}
    </div>
    {onFulfillmentChange && fulfillmentFilters.length ? (
      <div className="queue-rail-section">
        <p className="dub-card-label">Fulfillment</p>
        <button className={`queue-pill ${!activeFulfillment ? "active" : ""}`} type="button" onClick={() => onFulfillmentChange("")}>
          <span>All</span>
        </button>
        {fulfillmentFilters.map((filter) => (
          <button
            key={filter.key}
            className={`queue-pill ${filter.key === activeFulfillment ? "active" : ""}`}
            type="button"
            onClick={() => onFulfillmentChange(filter.key)}
          >
            <span>{filter.label || titleCase(filter.key)}</span>
            <strong>{filter.count}</strong>
          </button>
        ))}
      </div>
    ) : null}
  </aside>
);
