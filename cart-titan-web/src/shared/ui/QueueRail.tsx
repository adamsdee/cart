import type { BucketSummary, FulfillmentFilter, ServiceLevelFilter } from "../api/types";
import { titleCase } from "../formatting/format";

export const QueueRail = ({
  buckets,
  activeBucket,
  onBucketChange,
  fulfillmentFilters = [],
  activeFulfillment,
  onFulfillmentChange,
  serviceLevelFilters = [],
  activeServiceLevel,
  onServiceLevelChange,
}: {
  buckets: BucketSummary[];
  activeBucket: string;
  onBucketChange: (bucket: string) => void;
  fulfillmentFilters?: FulfillmentFilter[];
  activeFulfillment?: string;
  onFulfillmentChange?: (fulfillment: string) => void;
  serviceLevelFilters?: ServiceLevelFilter[];
  activeServiceLevel?: string;
  onServiceLevelChange?: (serviceLevel: string) => void;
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
    {onServiceLevelChange && serviceLevelFilters.length ? (
      <div className="queue-rail-section">
        <p className="dub-card-label">Service level</p>
        <button className={`queue-pill ${!activeServiceLevel ? "active" : ""}`} type="button" onClick={() => onServiceLevelChange("")}>
          <span>All</span>
        </button>
        {serviceLevelFilters.map((filter) => (
          <button
            key={filter.key}
            className={`queue-pill ${filter.key === activeServiceLevel ? "active" : ""}`}
            type="button"
            onClick={() => onServiceLevelChange(filter.key)}
          >
            <span>{filter.label || titleCase(filter.key)}</span>
            {typeof filter.count === "number" ? <strong>{filter.count}</strong> : null}
          </button>
        ))}
      </div>
    ) : null}
  </aside>
);
