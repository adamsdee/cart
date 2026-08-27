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
  onRowClick,
}: {
  rows: T[];
  columns: Array<Column<T>>;
  emptyTitle?: string;
  onRowClick?: (row: T) => void;
}) => {
  if (!rows.length) return <EmptyState title={emptyTitle} />;

  return (
    <div className="dub-card table-card">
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
            {rows.map((row, index) => (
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
                  <td key={column.key} className={column.className}>
                    {column.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
