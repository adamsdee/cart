import { api, ApiError, postJson } from "../api/client";

export const workflowActions = [
  { key: "picked", label: "Mark picked", status: "ready_to_pack", kind: "orders" },
  { key: "ready", label: "QC passed", status: "picked", kind: "orders" },
  { key: "assign", label: "Assign provider", status: "ready", kind: "logistics" },
  { key: "handover", label: "Record provider handover", status: "ready", kind: "logistics" },
  { key: "pickup_arrival", label: "Record pickup arrival", status: "ready", kind: "logistics" },
  { key: "locker_deposit", label: "Record locker deposit", status: "ready", kind: "logistics" },
  { key: "pickup_complete", label: "Complete pickup", status: "ready", kind: "logistics" },
  { key: "delivered", label: "Mark delivered", status: "in_progress", kind: "logistics" },
  { key: "pickup_ready", label: "Send pickup ready", status: "ready", kind: "logistics" },
  { key: "rework", label: "Return for rework", status: "picked", kind: "orders" },
] as const;
export type WorkflowAction = typeof workflowActions[number]["key"];
export type Eligibility = {
  id: string; external_order_ref: string; version: string;
  actions: Partial<Record<WorkflowAction, string | null>>;
  providers: { code: string; name: string; mode: string; matches_order?: boolean }[];
  assignment_id: string | null; provider_code: string | null;
};
export type WorkflowInput = {
  request_id: string; expected_version: string; note: string;
  pickup_recipient?: string; pickup_accepted?: boolean;
  provider_code?: string; handover_reference?: string;
  estimated_delivery_cost_amount?: string; actual_delivery_cost_amount?: string;
};
export type WorkflowJob = { id: string; reference: string; action: WorkflowAction; input: WorkflowInput };
export type WorkflowResult = WorkflowJob & { outcome: "updated" | "no_change" | "skipped" | "failed" | "unknown"; message: string };

export async function executeWorkflowJob(job: WorkflowJob): Promise<WorkflowResult> {
  const receiptPath = `/workflow/${job.id}/requests/${job.input.request_id}`;
  try {
    const result = await postJson<{ outcome: "updated" | "no_change"; message: string }>(`/workflow/${job.id}/actions/${job.action}`, job.input);
    return { ...job, ...result };
  } catch (error) {
    // A failed connection / server response may arrive after commit. Reconcile
    // the exact request receipt before presenting a retry; never infer success
    // just because another operator moved this order to the same status.
    if (!(error instanceof ApiError) || error.status >= 500) {
      try {
        await api(receiptPath);
        return { ...job, outcome: "updated", message: "Completed; confirmed after connection interruption" };
      } catch {
        return { ...job, outcome: "unknown", message: "Response lost. Retry will check the same request safely." };
      }
    }
    return { ...job, outcome: error.status === 409 ? "skipped" : "failed", message: error.message };
  }
}

export async function runWorkflowJobs(jobs: WorkflowJob[], onResult: (result: WorkflowResult) => void): Promise<WorkflowResult[]> {
  const results: WorkflowResult[] = [];
  let cursor = 0;
  await Promise.all(Array.from({ length: Math.min(4, jobs.length) }, async () => {
    while (cursor < jobs.length) {
      const job = jobs[cursor++];
      const result = await executeWorkflowJob(job);
      results.push(result);
      onResult(result);
    }
  }));
  return results;
}
