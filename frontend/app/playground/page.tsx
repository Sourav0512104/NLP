"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Play, RotateCcw, XCircle } from "lucide-react";
import { ExecutionTable } from "@/components/execution-table";
import {
  apiGet,
  apiPost,
  type DatabaseSchema,
  type DemoQuery,
  type GenerateResponse,
  type HealthStatus,
} from "@/lib/api";

export default function PlaygroundPage() {
  const [question, setQuestion] = useState("Return each product name and the total units ordered.");
  const [referenceSql, setReferenceSql] = useState(
    "SELECT p.name, SUM(oi.quantity) AS units FROM products p JOIN order_items oi ON p.product_id = oi.product_id GROUP BY p.product_id, p.name;",
  );
  const [tier, setTier] = useState("T0");
  const [selectedModel, setSelectedModel] = useState("");
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [relevantTables, setRelevantTables] = useState<string[]>(["products", "order_items"]);
  const [removeField, setRemoveField] = useState("");
  const [schema, setSchema] = useState<DatabaseSchema | null>(null);
  const [demoQueries, setDemoQueries] = useState<DemoQuery[]>([]);
  const [selectedDemoId, setSelectedDemoId] = useState("");
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      const [schemaRes, demosRes, healthRes] = await Promise.all([
        apiGet<DatabaseSchema>("/api/database/schema").catch(() => null),
        apiGet<{ queries: DemoQuery[] }>("/api/evaluation/demo-queries").catch(() => ({ queries: [] })),
        apiGet<HealthStatus>("/api/health").catch(() => null),
      ]);
      if (!active) return;
      if (schemaRes) {
        setSchema(schemaRes);
      }
      if (demosRes.queries?.length) {
        setDemoQueries(demosRes.queries);
      }
      if (healthRes) {
        const installed = healthRes.baseline_model?.installed_models ?? [];
        const fallback = healthRes.baseline_model_id ? [healthRes.baseline_model_id] : [];
        const models = installed.length ? installed : fallback;
        setAvailableModels(models);
        setSelectedModel((prev) => prev || healthRes.baseline_model_id || models[0] || "");
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  function applyDemo(demoId: string) {
    setSelectedDemoId(demoId);
    setResult(null);
    const demo = demoQueries.find((q) => q.id === demoId);
    if (!demo) return;
    setQuestion(demo.question);
    setReferenceSql(demo.reference_sql);
    setRelevantTables(demo.relevant_tables);
    setTier(demo.default_tier || "T0");
    setRemoveField(demo.remove_field || "");
  }

  function toggleTable(tableName: string) {
    setRelevantTables((prev) =>
      prev.includes(tableName) ? prev.filter((item) => item !== tableName) : [...prev, tableName],
    );
  }

  async function run() {
    setLoading(true);
    setResult(null);
    try {
      const data = await apiPost<GenerateResponse>("/api/generate", {
        question,
        tier,
        relevant_tables: relevantTables.length ? relevantTables : undefined,
        remove_field: tier === "T3" && removeField.trim() ? removeField.trim() : undefined,
        reference_sql: referenceSql.trim() ? referenceSql.trim() : undefined,
        model: selectedModel || undefined,
      });
      setResult(data);
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : "Request failed";
      setResult({ error: message } as GenerateResponse);
    } finally {
      setLoading(false);
    }
  }

  const allColumns =
    schema?.tables
      .filter((t) => relevantTables.length === 0 || relevantTables.includes(t.name))
      .flatMap((t) => t.columns.map((c) => `${t.name}.${c.name}`)) ?? [];

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6 flex items-end justify-between">
        <div>
          <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Inference</div>
          <h1 className="mt-2 text-[26px] font-semibold tracking-tight">SQL Playground</h1>
          <p className="mt-1 text-[12px] text-slate-500">
            Test individual queries across noise tiers (T0–T3) and compare generated SQL against the reference SQL.
          </p>
        </div>
        <button
          onClick={() => {
            setQuestion("");
            setReferenceSql("");
            setSelectedDemoId("");
            setResult(null);
          }}
          className="flex h-9 items-center gap-2 rounded-md border border-slate-200 bg-white px-3 text-[12px] font-medium text-slate-600"
        >
          <RotateCcw size={14} /> Reset
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
        <div className="space-y-4">
          <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
            {demoQueries.length > 0 && (
              <div>
                <label className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  Load demo query (with Reference SQL)
                </label>
                <select
                  value={selectedDemoId}
                  onChange={(e) => applyDemo(e.target.value)}
                  className="mt-2 h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-[12px]"
                >
                  <option value="">Select a preset demo query…</option>
                  {demoQueries.map((demo) => (
                    <option key={demo.id} value={demo.id}>
                      [{demo.default_tier}] {demo.question}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label className="text-[12px] font-semibold text-slate-700">Natural-language question</label>
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                className="mt-2 min-h-20 w-full resize-none rounded-lg border border-slate-200 px-4 py-3 text-[13px] outline-none focus:border-slate-400"
              />
            </div>

            <div>
              <label className="text-[12px] font-semibold text-slate-700">
                Reference SQL <span className="font-normal text-slate-400">(optional, used to check correctness)</span>
              </label>
              <textarea
                value={referenceSql}
                onChange={(event) => setReferenceSql(event.target.value)}
                placeholder="SELECT ... or UNANSWERABLE"
                className="mt-2 min-h-16 w-full resize-none rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-[12px] outline-none focus:border-slate-400"
              />
            </div>

            <div>
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Relevant tables ({relevantTables.length} selected; others become noise distractors in T1/T2)
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {schema?.tables?.map((t) => {
                  const selected = relevantTables.includes(t.name);
                  return (
                    <button
                      type="button"
                      key={t.name}
                      onClick={() => toggleTable(t.name)}
                      className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition ${
                        selected
                          ? "border-slate-900 bg-slate-900 text-white"
                          : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                      }`}
                    >
                      {t.name}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="flex flex-wrap items-center gap-3">
                {availableModels.length > 0 && (
                  <select
                    value={selectedModel}
                    onChange={(event) => setSelectedModel(event.target.value)}
                    aria-label="Select Ollama model"
                    className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[12px] font-medium"
                  >
                    {availableModels.map((m) => (
                      <option key={m} value={m}>
                        {m.includes("finetuned") ? `${m} (Fine-tuned)` : `${m} (Baseline)`}
                      </option>
                    ))}
                  </select>
                )}

                <select
                  value={tier}
                  onChange={(event) => setTier(event.target.value)}
                  className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[12px]"
                >
                  <option value="T0">T0 — Clean (0 distractors)</option>
                  <option value="T1">T1 — Moderate noise (5 distractors)</option>
                  <option value="T2">T2 — High noise (15 distractors)</option>
                  <option value="T3">T3 — Missing schema (Unanswerable)</option>
                </select>

                {tier === "T3" && (
                  <input
                    value={removeField}
                    onChange={(e) => setRemoveField(e.target.value)}
                    list="schema-columns-list"
                    placeholder="table.column to remove (e.g. customers.country)"
                    className="h-9 w-64 rounded-md border border-slate-200 px-3 font-mono text-[11px] outline-none focus:border-slate-400"
                  />
                )}
                <datalist id="schema-columns-list">
                  {allColumns.map((col) => (
                    <option key={col} value={col} />
                  ))}
                </datalist>
              </div>

              <button
                onClick={() => void run()}
                disabled={loading || !question.trim()}
                className="flex h-9 items-center gap-2 rounded-md bg-slate-950 px-4 text-[12px] font-semibold text-white disabled:opacity-50"
              >
                <Play size={14} fill="currentColor" /> {loading ? "Running…" : "Run inference"}
              </button>
            </div>
          </section>

          {result && (
            <section className="rounded-xl border border-slate-200 bg-white">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3">
                <span className="text-[12px] font-semibold">
                  Generated result {result.tier ? `(${result.tier})` : ""}{" "}
                  {result.model ? <span className="font-normal text-slate-500">· {result.model}</span> : null}
                </span>
                {result.comparison && (
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                      result.comparison.execution_correct
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-red-50 text-red-700"
                    }`}
                  >
                    {result.comparison.execution_correct ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
                    {result.comparison.execution_correct ? "Execution Match" : "Mismatch"} ({result.comparison.match_detail})
                  </span>
                )}
              </div>
              {result.error ? (
                <div className="p-5 text-[13px] text-red-700">{result.error}</div>
              ) : (
                <div className="space-y-5 p-5">
                  <div className="flex flex-wrap gap-2 text-[11px]">
                    <span className="rounded-md bg-slate-100 px-2.5 py-1 text-slate-700">
                      Relevant: <strong>{result.relevant_tables?.join(", ") || "—"}</strong>
                    </span>
                    <span className="rounded-md bg-amber-50 px-2.5 py-1 text-amber-800">
                      Injected distractors ({result.distractors?.length ?? 0}):{" "}
                      <strong>{result.distractors?.length ? result.distractors.join(", ") : "None"}</strong>
                    </span>
                    {result.removed_field && (
                      <span className="rounded-md bg-red-50 px-2.5 py-1 text-red-700">
                        Removed field: <strong>{result.removed_field}</strong>
                      </span>
                    )}
                  </div>

                  <div>
                    <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Schema link</div>
                    <pre className="whitespace-pre-wrap rounded-lg bg-slate-950 p-3 text-[12px] text-slate-200">
                      {result.schema_link || "No schema link parsed"}
                    </pre>
                  </div>

                  <div className={`grid gap-4 ${result.reference_sql ? "md:grid-cols-2" : ""}`}>
                    <div>
                      <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Generated SQL</div>
                      <pre className="whitespace-pre-wrap rounded-lg bg-slate-950 p-3 text-[12px] text-slate-200">
                        {result.sql || "No valid SQL statement could be extracted."}
                      </pre>
                    </div>
                    {result.reference_sql && (
                      <div>
                        <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Reference SQL (Gold)</div>
                        <pre className="whitespace-pre-wrap rounded-lg bg-slate-900 p-3 text-[12px] text-emerald-200">
                          {result.reference_sql}
                        </pre>
                      </div>
                    )}
                  </div>

                  {result.format_error && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-[12px] text-amber-800">
                      Output format issue: {result.format_error}
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-lg border border-slate-200 p-3">
                      <div className="text-[11px] text-slate-500">SQL Verifier</div>
                      <div className={`mt-1 text-[13px] font-semibold ${result.verifier.valid ? "text-emerald-700" : "text-amber-700"}`}>
                        {result.verifier.valid ? "Valid" : result.verifier.abstained ? "Abstained (UNANSWERABLE)" : "Issues found"}
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-200 p-3">
                      <div className="text-[11px] text-slate-500">Predicted rows</div>
                      <div className="mt-1 text-[13px] font-semibold">{result.verifier.execution?.rows?.length ?? 0}</div>
                    </div>
                  </div>

                  {result.verifier.issues?.length > 0 && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-[12px] text-amber-800">
                      {result.verifier.issues.join(" · ")}
                    </div>
                  )}

                  <div className={`grid gap-4 ${result.comparison?.reference_execution ? "md:grid-cols-2" : ""}`}>
                    <ExecutionTable
                      title={
                        result.verifier.context_issues?.length
                          ? "Predicted Output (ran on full DB, violates supplied schema)"
                          : "Predicted Output"
                      }
                      execution={result.verifier.execution}
                    />
                    {result.comparison?.reference_execution && (
                      <ExecutionTable title="Expected Output (Reference SQL)" execution={result.comparison.reference_execution} />
                    )}
                  </div>

                  <details className="rounded-lg border border-slate-200 p-3">
                    <summary className="cursor-pointer text-[11px] font-semibold text-slate-600">
                      View supplied schema context & raw model response
                    </summary>
                    <div className="mt-3 space-y-3">
                      <div>
                        <div className="text-[11px] font-semibold text-slate-500">Supplied schema ({result.tier})</div>
                        <pre className="mt-1 whitespace-pre-wrap rounded bg-slate-50 p-2 text-[11px] text-slate-700">
                          {result.supplied_schema}
                        </pre>
                      </div>
                      <div>
                        <div className="text-[11px] font-semibold text-slate-500">Raw model response</div>
                        <pre className="mt-1 whitespace-pre-wrap rounded bg-slate-50 p-2 text-[11px] text-slate-700">
                          {result.raw_response}
                        </pre>
                      </div>
                    </div>
                  </details>
                </div>
              )}
            </section>
          )}
        </div>

        <aside className="rounded-xl border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <span className="text-[13px] font-semibold">Database schema</span>
            <span className="text-[11px] text-slate-500">{schema?.tables?.length ?? 0} tables</span>
          </div>
          <div className="max-h-[700px] space-y-2 overflow-auto p-4">
            {schema?.tables?.map((table) => (
              <details key={table.name} className="rounded-lg border border-slate-200">
                <summary className="cursor-pointer px-3 py-2 text-[12px] font-semibold text-slate-800">{table.name}</summary>
                <div className="border-t border-slate-100 px-3 py-2">
                  {table.columns.map((column) => (
                    <div key={column.name} className="flex justify-between py-1 text-[11px]">
                      <span className="font-mono text-slate-700">{column.name}</span>
                      <span className="text-slate-400">{column.type}</span>
                    </div>
                  ))}
                </div>
              </details>
            ))}
          </div>
        </aside>
      </div>
    </div>
  );
}
