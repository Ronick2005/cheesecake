import type { ReactNode } from "react";

interface Props {
  columns: string[];
  empty: string;
  /** Table rows. On small screens every row becomes a card. */
  children: ReactNode[];
}

export function Table({ columns, empty, children }: Props) {
  if (!children.length) {
    return (
      <div className="sheet">
        <p className="soft nothing-yet">{empty}</p>
      </div>
    );
  }
  return (
    <div className="sheet">
      <table className="cards">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
