import { useAuth } from "../../shared/auth/AuthContext";
import { SettlementMovedToOdoo } from "../settlement-review/SettlementMovedToOdoo";
import { useSearchParams } from "react-router-dom";
import { OperationalQueueRoute } from "../orders/OperationalQueueRoute";
import { SettlementWorkspace } from "../settlement-review/SettlementReviewPage";

export function FinanceReviewPage() {
  const [params, setParams] = useSearchParams();
  const { user } = useAuth();
  if (user?.settlement_workspace_retired) {
    return params.get("tab") === "settlements" ? <SettlementMovedToOdoo /> : <OperationalQueueRoute kind="finance" />;
  }
  if (params.get("tab") === "settlements") return <SettlementWorkspace />;
  return (
    <div className="finance-review-shell">
      <div className="finance-review-tabs">
        <button className="dub-button dub-button-primary" type="button">
          Order finance queue
        </button>
        <button
          className="dub-button dub-button-outline"
          type="button"
          onClick={() => setParams({ tab: "settlements" })}
        >
          Settlement batches
        </button>
      </div>
      <OperationalQueueRoute kind="finance" />
    </div>
  );
}
