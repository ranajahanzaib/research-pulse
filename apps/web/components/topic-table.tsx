"use client";

import type { AtlasTopic } from "@/lib/atlas";
import { useAtlasStore } from "@/lib/atlas-store";
import { flexRender } from "@tanstack/react-table";
import {
  getCoreRowModel,
  legacyCreateColumnHelper,
  useLegacyTable,
  type LegacyColumnDef,
} from "@tanstack/react-table/legacy";
const column = legacyCreateColumnHelper<AtlasTopic>();
const columns = [
  column.accessor("name", { header: "Research topic" }),
  column.accessor("field", { header: "Field" }),
  column.accessor("papers", {
    header: "Papers",
    cell: (info) => info.getValue().toLocaleString(),
  }),
  column.accessor("growth", {
    header: "Growth",
    cell: (info) => {
      const growth = info.getValue();
      return growth === null ? "—" : `${growth > 0 ? "+" : ""}${(growth * 100).toFixed(0)}%`;
    },
  }),
] as unknown as LegacyColumnDef<AtlasTopic, unknown>[];
export function TopicTable({ topics }: { topics: AtlasTopic[] }) {
  const selected = useAtlasStore((state) => state.selectedTopicId);
  const select = useAtlasStore((state) => state.selectTopic);
  const table = useLegacyTable({
    data: topics,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });
  return (
    <div className="table-wrap">
      <table>
        <thead>
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id}>
              {group.headers.map((header) => (
                <th key={header.id}>
                  {flexRender(
                    header.column.columnDef.header,
                    header.getContext(),
                  )}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr key={row.id} className={row.original.id === selected ? "selected-row" : undefined}>
              {row.getVisibleCells().map((cell) => (
                <td key={cell.id}>
                  {cell.column.id === "name" ? (
                    <button className="topic-select" onClick={() => select(row.original.id)} aria-pressed={row.original.id === selected}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </button>
                  ) : flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
