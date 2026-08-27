import { useQuery } from "@tanstack/react-query";
import { api } from "../../shared/api/client";
import { PageHeader } from "../../shared/ui/PageHeader";
import { EmptyState, ErrorState, LoadingState } from "../../shared/ui/StateViews";

type ExportManifest = {
  workspace: string;
  access_rule: string;
  message: string;
  items: Array<{ id: string; label: string; created_at?: string }>;
};

export const ExportsPage = () => {
  const manifestQuery = useQuery({
    queryKey: ["exports", "manifest"],
    queryFn: () => api<ExportManifest>("/exports/manifest"),
  });

  if (manifestQuery.isLoading) return <LoadingState label="Loading exports" />;
  if (manifestQuery.isError) return <ErrorState message={manifestQuery.error.message} onRetry={() => void manifestQuery.refetch()} />;

  const manifest = manifestQuery.data;

  return (
    <div className="route-stack" data-route="exports">
      <PageHeader
        kicker="Exports"
        title="Operational packets"
        copy="Downloadable warehouse, finance, and operational extracts appear here when generated."
      />
      {!manifest?.items.length ? (
        <EmptyState title="No exports yet" copy={manifest?.message || "New downloads will appear here when they are generated."} />
      ) : (
        <section className="dub-card table-card">
          <table className="dub-table">
            <thead>
              <tr>
                <th>Export</th>
                <th>Created</th>
                <th>Access rule</th>
              </tr>
            </thead>
            <tbody>
              {manifest.items.map((item) => (
                <tr key={item.id}>
                  <td>{item.label}</td>
                  <td>{item.created_at || "-"}</td>
                  <td>{manifest.access_rule}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
};
