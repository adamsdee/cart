import type { BucketSummary } from "../api/types";
import { titleCase } from "../formatting/format";

export const QueueRail = ({
  buckets,
  activeBucket,
  onBucketChange,
}: {
  buckets: BucketSummary[];
  activeBucket: string;
  onBucketChange: (bucket: string) => void;
}) => (
  <aside className="queue-rail">
    {buckets
      .filter((bucket) => bucket.is_visible !== false)
      .map((bucket) => (
        <button key={bucket.key} className={`queue-pill ${bucket.key === activeBucket ? "active" : ""}`} type="button" onClick={() => onBucketChange(bucket.key)}>
          <span>{bucket.label || titleCase(bucket.key)}</span>
          <strong>{bucket.count}</strong>
        </button>
      ))}
  </aside>
);
