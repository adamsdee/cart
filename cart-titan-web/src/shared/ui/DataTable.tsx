import type { ReactNode } from "react";
import { EmptyState } from "./StateViews";

export type Column<T> = {
  key: string;
  header: ReactNode;
  render: (row: T) => ReactNode;
  className?: string;
};

export const DataTable = <T extends { id?: string | number }>({
  rows,
  columns,
  emptyTitle = "Nothing to show here",
  isRefreshing = false,
  skeletonRows = 5,
  onRowClick,
}: {
  rows: T[];
  columns: Array<Column<T>>;
  emptyTitle?: string;
  isRefreshing?: boolean;
  skeletonRows?: number;
  onRowClick?: (row: T) => void;
}) => {
  if (!rows.length && !isRefreshing) return <EmptyState title={emptyTitle} />;

  return (
    <div className={`dub-card table-card ${isRefreshing ? "table-card-refreshing" : ""}`} aria-busy={isRefreshing}>
      <div className="dub-table-wrap">
        <table className="dub-table">
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column.key} className={column.className}>
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {isRefreshing && !rows.length
              ? Array.from({ length: skeletonRows }).map((_, index) => (
                  <tr key={`skeleton-${index}`} className="table-skeleton-row">
                    {columns.map((column) => (
                      <td key={column.key} className={column.className}>
                        <span className="table-skeleton-bar" />
                      </td>
                    ))}
                  </tr>
                ))
              : rows.map((row, index) => (
              <tr
                key={String(row.id ?? index)}
                tabIndex={onRowClick ? 0 : undefined}
                onClick={() => onRowClick?.(row)}
                onKeyDown={(event) => {
                  if (!onRowClick) return;
                  if (event.key !== "Enter" && event.key !== " ") return;
                  event.preventDefault();
                  onRowClick(row);
                }}
              >
                {columns.map((column) => (
                  <td key={column.key} className={column.className} data-label={typeof column.header === "string" ? column.header : undefined}>
                    {column.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {isRefreshing ? <div className="table-refresh-indicator"><span /> Updating queue</div> : null}
    </div>
  );
};
