"use client";

import { useEffect, useState } from "react";
import { Database, Plus } from "lucide-react";
import { apiGet, apiPost, type DatabaseEntry } from "@/lib/api";

type Column = { name: string; type: string };

export default function DatabasesPage() {
  const [databases, setDatabases] = useState<DatabaseEntry[]>([]);
  const [name, setName] = useState("Inventory Analysis");
  const [tableName, setTableName] = useState("products");
  const [columns, setColumns] = useState("product_id INTEGER primary\nname TEXT\nprice REAL\ncategory TEXT");
  const [rows, setRows] = useState('[{"product_id":1,"name":"Keyboard","price":89.99,"category":"Peripherals"}]');
  const [message, setMessage] = useState("");

  async function reloadDatabases() {
    setDatabases(await apiGet<DatabaseEntry[]>("/api/databases"));
  }

  useEffect(() => {
    let active = true;
    apiGet<DatabaseEntry[]>("/api/databases")
      .then((data) => {
        if (active) setDatabases(data);
      })
      .catch(() => null);
    return () => {
      active = false;
    };
  }, []);

  async function createDatabase() {
    setMessage("");
    const parsedColumns: Column[] = [];
    const primaryKeys: string[] = [];
    for (const line of columns
      .split("\n")
      .map((item) => item.trim())
      .filter(Boolean)) {
      const [columnName, type = "TEXT", ...flags] = line.split(/[\s|]+/);
      parsedColumns.push({ name: columnName, type });
      if (flags.some((f) => f.toLowerCase() === "primary")) primaryKeys.push(columnName);
    }
    let parsedRows: Record<string, unknown>[] = [];
    try {
      parsedRows = JSON.parse(rows) as Record<string, unknown>[];
    } catch {
      setMessage("Rows must be a valid JSON array.");
      return;
    }

    try {
      await apiPost("/api/databases", {
        name,
        tables: [{ name: tableName, columns: parsedColumns, primary_keys: primaryKeys, rows: parsedRows }],
      });
      setMessage("Database created and selected.");
      await reloadDatabases();
    } catch (error: unknown) {
      setMessage(error instanceof Error ? error.message : "Failed to create database");
    }
  }

  async function selectDatabase(id: string) {
    setMessage("");
    try {
      await apiPost(`/api/databases/${encodeURIComponent(id)}/select`);
      await reloadDatabases();
      setMessage(`Selected active database: ${id}`);
    } catch (error: unknown) {
      setMessage(error instanceof Error ? error.message : "Failed to select database");
    }
  }

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6">
        <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Data sources</div>
        <h1 className="mt-2 text-[26px] font-semibold tracking-tight">Databases</h1>
      </div>

      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <section className="rounded-xl border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-5 py-4 text-[13px] font-semibold">Available databases</div>
          <div className="space-y-1 p-3">
            {databases.map((database) => (
              <button
                key={database.id}
                onClick={() => void selectDatabase(database.id)}
                className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-3 text-left transition ${
                  database.active ? "bg-slate-100 ring-1 ring-slate-300" : "hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center gap-3">
                  <div className="grid h-9 w-9 place-items-center rounded-lg bg-slate-100 text-slate-600">
                    <Database size={16} />
                  </div>
                  <div>
                    <div className="text-[12px] font-semibold text-slate-900">{database.name}</div>
                    <div className="mt-1 text-[11px] capitalize text-slate-500">{database.source}</div>
                  </div>
                </div>
                {database.active && (
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                    Active
                  </span>
                )}
              </button>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 border-b border-slate-200 pb-4 text-[13px] font-semibold">
            <Plus size={15} /> Create custom database
          </div>
          <div className="mt-5 grid gap-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-[12px] font-medium text-slate-700">
                Database name
                <input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  className="mt-2 h-10 w-full rounded-md border border-slate-200 px-3 text-[12px] outline-none focus:border-slate-400"
                />
              </label>
              <label className="text-[12px] font-medium text-slate-700">
                Table name
                <input
                  value={tableName}
                  onChange={(event) => setTableName(event.target.value)}
                  className="mt-2 h-10 w-full rounded-md border border-slate-200 px-3 text-[12px] outline-none focus:border-slate-400"
                />
              </label>
            </div>
            <label className="text-[12px] font-medium text-slate-700">
              Columns
              <textarea
                value={columns}
                onChange={(event) => setColumns(event.target.value)}
                className="mt-2 min-h-32 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-[12px] outline-none focus:border-slate-400"
              />
              <span className="mt-1 block text-[10px] font-normal text-slate-400">
                Format: column_name TYPE (optionally add &quot;primary&quot; to mark a primary key).
              </span>
            </label>
            <label className="text-[12px] font-medium text-slate-700">
              Rows as JSON
              <textarea
                value={rows}
                onChange={(event) => setRows(event.target.value)}
                className="mt-2 min-h-24 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-[12px] outline-none focus:border-slate-400"
              />
            </label>
            {message && (
              <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[12px] text-slate-600">{message}</div>
            )}
            <button
              onClick={() => void createDatabase()}
              className="h-10 w-fit rounded-md bg-slate-950 px-4 text-[12px] font-semibold text-white"
            >
              Create database
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}
