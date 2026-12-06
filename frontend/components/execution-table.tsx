"use client";

import type { ExecutionResult } from "@/lib/api";

interface ExecutionTableProps {
  title: string;
  execution: ExecutionResult | null | undefined;
  emptyMessage?: string;
}

export function ExecutionTable({ title, execution, emptyMessage = "No rows returned" }: ExecutionTableProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-3 py-2 text-[11px] font-semibold text-slate-600">
        <span>{title}</span>
        {execution && !execution.error && (
          <span className="font-normal text-slate-500">
            {execution.rows?.length ?? 0} row{(execution.rows?.length ?? 0) === 1 ? "" : "s"}
            {execution.truncated ? " (truncated)" : ""}
          </span>
        )}
      </div>
      {!execution ? (
        <div className="px-3 py-3 text-[11px] text-slate-400">{emptyMessage}</div>
      ) : execution.error ? (
        <div className="px-3 py-3 text-[11px] text-red-700">{execution.error}</div>
      ) : execution.rows.length === 0 ? (
        <div className="px-3 py-3 text-[11px] text-slate-400">0 rows returned</div>
      ) : (
        <div className="max-h-56 overflow-auto">
          <table className="w-full text-left text-[11px]">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
              <tr>
                {(execution.columns?.length ? execution.columns : Object.keys(execution.rows[0])).map((col) => (
                  <th key={col} className="whitespace-nowrap px-3 py-1.5 font-mono font-medium">
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {execution.rows.slice(0, 25).map((row, idx) => {
                const cols = execution.columns?.length ? execution.columns : Object.keys(row);
                return (
                  <tr key={idx}>
                    {cols.map((col) => (
                      <td key={col} className="whitespace-nowrap px-3 py-1.5 font-mono text-slate-700">
                        {row[col] === null || row[col] === undefined ? "NULL" : String(row[col])}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
